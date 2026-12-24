"""Fresh per-trial CLI workspace on the host or in an optional Docker container."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Lock

from .common import CallError, save_video
from .profiles import HARNESSES
from .relay import ModelMismatch
from .worker import (
    AntigravityPermissionError,
    GatewayStatus,
    IncompleteClaudeTurn,
    invoke,
)


def input_name(i, rel, prompt):
    """Keep names referenced by the prompt. Strip unrelated source filenames."""
    name = Path(rel).name
    if name in prompt and re.fullmatch(r"[\w .()-]+\.[a-zA-Z0-9]{1,8}", name):
        return name
    match = re.fullmatch(r"(clip_)?([a-f0-9]{8})(?:[a-f0-9]{24})?\.mp4", name)
    if match and match[2] in prompt:
        return (match[1] or "") + match[2] + ".mp4"
    return f"{i:03d}" + Path(rel).suffix.lower()


def input_files(root, q, dst):
    dst.mkdir(parents=True)
    names = []
    for i, rel in enumerate(q["media"], 1):
        filename = input_name(i, rel, q["prompt"])
        if (dst / filename).exists():
            raise ValueError("Duplicate input filename: " + filename)
        shutil.copyfile(root / rel, dst / filename)
        names.append("input/" + filename)
    return names


def image_task(q):
    return "two annotated 720 × 1280 pixel images" in q["prompt"].lower()


def collect_images(work, dest, result):
    """Only collect the two requested regular files before the workspace disappears."""
    images = work / "outputs"
    paths, warnings = [], []
    for filename in ("001.png", "002.png"):
        src = images / filename
        if (
            images.is_symlink()
            or src.is_symlink()
            or not src.is_file()
            or not 32 <= src.stat().st_size <= 32 * 1024 * 1024
        ):
            warnings.append(f"{filename} missing or invalid")
            continue
        with src.open("rb") as f:
            header = f.read(24)
        if not header.startswith(b"\x89PNG\r\n\x1a\n") or header[12:16] != b"IHDR":
            warnings.append(f"{filename} is not a PNG")
            continue
        if (int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")) != (
            720,
            1280,
        ):
            warnings.append(f"{filename} is not 720 x 1280")
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest / filename)
        paths.append((dest / filename).relative_to(dest.parents[2]).as_posix())
    result["output_files"] = paths
    if warnings:
        result["output_warnings"] = warnings


def inspect_image(name, image):
    if not shutil.which("docker"):
        raise ValueError("Docker is required for --docker. Omit this flag to use the local CLI.")
    binary = HARNESSES[name].binary
    check = subprocess.run(
        ["docker", "run", "--pull=never", "--network=none", "--rm", image, binary, "--version"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if check.returncode or not check.stdout.strip():
        raise ValueError(f"Missing or unusable {binary}. Build the local {image} image first.")
    return check.stdout.strip().splitlines()[0][:150]


class Native:
    def __init__(self, name, key, image, model, effort, base=None, command=None, profile=None):
        self._tools_lock = Lock()
        self.command = command
        self.image = image
        self.spec = {
            "name": name,
            "profile": profile,
            "key": key,
            "model": model,
            "effort": effort,
            "base": base,
        }

    def ask(self, root, q, image_dir=None, video_dir=None):
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            if not self.image:
                if not self.command:
                    raise CallError("Local CLI was not prepared", fatal=True)
                home, work = tmp / "profile", tmp / "work"
                home.mkdir(mode=0o700)
                files = input_files(root, q, work / "input")
                spec = dict(self.spec, files=files, prompt=q["prompt"])
                if video_dir is not None or image_dir is not None:
                    (work / "outputs").mkdir()
                if image_dir is not None:
                    spec["prompt"] += (
                        "\n\nSave the requested images in order as outputs/001.png "
                        "and outputs/002.png in the working directory. "
                        "Include both paths in your final response."
                    )
                from .media import AUDIO, IMAGE, VIDEO

                if any(Path(f).suffix in (*AUDIO, *VIDEO, ".zip") for f in files):
                    from .install import media_tools

                    with self._tools_lock:
                        spec["media_bin"] = media_tools()
                if spec["name"] == "minimax" and sys.platform == "darwin":
                    spec["isolated_media"] = any(
                        Path(f).suffix in (*AUDIO, *VIDEO, ".zip") for f in files
                    )
                if spec["name"] == "claude" and sys.platform == "darwin":
                    spec["isolated_media"] = True
                    if any(Path(f).suffix in (*IMAGE, *VIDEO, ".zip") for f in files):
                        from .install import mac_image_libs

                        with self._tools_lock:
                            spec["image_libs"] = mac_image_libs()
                try:
                    result = invoke(spec, home, work, self.command)
                    if image_dir is not None:
                        collect_images(work, image_dir, result)
                    elif video_dir is not None:
                        save_video(work, video_dir, result)
                    if "image_libs" in spec:
                        result["image_tools"] = ["sips"] + (
                            ["Pillow", "NumPy"] if spec["image_libs"] else []
                        )
                    return result
                except AntigravityPermissionError as exc:
                    raise CallError(str(exc)) from None
                except IncompleteClaudeTurn as exc:
                    raise CallError(str(exc), retryable=True) from None
                except ModelMismatch as exc:
                    raise CallError(str(exc), fatal=True) from None
                except GatewayStatus as exc:
                    code = exc.args[0]
                    raise CallError(
                        f"Gateway HTTP {code}. Check the model, key and request capabilities.",
                        retryable=code in (408, 429) or code >= 500,
                        fatal=code in (401, 402, 403, 404),
                    ) from None
                except subprocess.CalledProcessError as exc:
                    # Never persist stderr, argv or tool transcripts which can contain credentials.
                    log = (exc.stderr or "").lower()
                    if spec.get("isolated_media") and "sandbox-exec:" in log:
                        raise CallError(
                            "Cannot start the macOS media sandbox. Run from a regular macOS terminal.",
                            fatal=True,
                        ) from None
                    if any(
                        k in log
                        for k in ("unauthorized", "invalid api key", "invalid_api_key", "401 ")
                    ):
                        raise CallError(
                            "Authentication failed. Check the selected route and key.", fatal=True
                        ) from None
                    if any(
                        k in log for k in ("rate limit", "429 ", "server overloaded", "econnreset")
                    ):
                        raise CallError(
                            "CLI connection or rate limit error", retryable=True
                        ) from None
                    raise CallError(
                        f"CLI exited {exc.returncode}. Check model ID, provider and CLI version.",
                        fatal=True,
                    ) from None
                except (ValueError, KeyError, TypeError, AttributeError):
                    raise CallError("CLI did not return a valid final response.") from None
            files = input_files(root, q, tmp / "input")
            # Docker's unprivileged worker may only read this one mounted input directory.
            (tmp / "input").chmod(0o755)
            for f in (tmp / "input").iterdir():
                f.chmod(0o444)
            worker = Path(__file__).with_name("worker.py").resolve()
            cmd = [
                "docker",
                "run",
                "--pull=never",
                "--rm",
                "-i",
                "--init",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--workdir",
                "/work",
                "--user",
                "node",
                "-e",
                "HOME=/home/node",
                "-v",
                f"{tmp}/input:/work/input:ro",
                "-v",
                f"{worker}:/worker.py:ro",
                "-v",
                f"{worker.with_name('relay.py')}:/relay.py:ro",
                "-v",
                f"{worker.with_name('profiles.py')}:/profiles.py:ro",
                "-v",
                f"{worker.with_name('claude.py')}:/claude.py:ro",
                self.image,
                "python3",
                "-I",
                "/worker.py",
            ]
            result = subprocess.run(
                cmd,
                check=False,
                input=json.dumps(dict(self.spec, files=files, prompt=q["prompt"])),
                text=True,
                capture_output=True,
            )
        if result.returncode:
            detail = result.stderr.strip()
            if not detail.startswith("native process exit ") or not detail[20:].isdigit():
                detail = f"Worker exit {result.returncode}"
            raise CallError(
                detail + ". Check CLI, model, permissions, input support and credentials."
            )
        try:
            record = json.loads(result.stdout)
            if not record["raw_response"].strip():
                raise ValueError()
            return record
        except (KeyError, ValueError, TypeError, AttributeError):
            raise CallError("Unrecognized native response") from None
