"""Per-profile CLI installation in a private tool cache. No global npm installs."""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from functools import lru_cache
from pathlib import Path

from .profiles import HARNESSES
from .worker import clean_env

NODE = "24.24.0"
CLAUDE = "2.1.352"
ZCODE = "82a618d43999f50b22115cfba5d602ec2c6b9e8b"
PACKAGES = {
    "kimi": ("@moonshot-ai/kimi-code", "2.10.2", "dist/main.mjs"),
    "deepseek": ("@deepseek-ai/dsh", "0.3.0-rc.4", "lib/bin.js"),
    "qwen": ("@qwen-code/qwen-code", "0.31.0", "cli-entry.js"),
    "minimax": ("@minimax-ai/code", "0.9.2", "cli.js"),
}
WINDOWS = os.name == "nt"


def download(url, path, digest=None, algorithm="sha256"):
    if not url.startswith("https://"):
        raise ValueError("Expected HTTPS download")
    check = hashlib.new(algorithm)
    with urllib.request.urlopen(url, timeout=90) as response, path.open("wb") as out:
        for block in iter(lambda: response.read(1024 * 1024), b""):
            check.update(block)
            out.write(block)
    if digest and check.hexdigest() != digest.lower():
        raise ValueError("Downloaded package does not match its release manifest")


def architecture():
    arch = platform.machine().lower()
    if arch in ("x86_64", "amd64"):
        return "x64"
    if arch in ("arm64", "aarch64"):
        return "arm64"
    raise ValueError("Automatic installation needs an x64 or arm64 machine")


def unpack(archive, folder):
    # Extract only regular files under the archive's top-level directory.
    def copy(path, src, mode):
        parts = path.split("/")[1:]
        if not parts or any(x in ("", ".", "..") or "\\" in x or ":" in x for x in parts):
            raise ValueError("Unexpected archive path")
        dst = folder.joinpath(*parts)
        dst.parent.mkdir(parents=True, exist_ok=True)
        with src, dst.open("wb") as out:
            shutil.copyfileobj(src, out)
        if mode & 0o111:
            dst.chmod(0o755)

    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            for f in z.infolist():
                if not f.is_dir():
                    copy(f.filename, z.open(f), f.external_attr >> 16)
    else:
        with tarfile.open(archive, "r:gz") as tar:
            for f in tar:
                if f.isfile():
                    copy(f.name, tar.extractfile(f), f.mode)


def node_runtime(root):
    """Return the absolute Node executable and npm CLI. Use a matching local pair if possible."""
    local = shutil.which("node")
    if local and Path(local).is_absolute():
        node = Path(local).resolve()
        with tempfile.TemporaryDirectory() as temp:
            version = subprocess.run(
                [str(node), "--version"],
                check=False,
                env=clean_env(Path(temp)),
                cwd=temp,
                capture_output=True,
                text=True,
                timeout=15,
            )
        match = re.match(r"v(\d+)\.(\d+)\.(\d+)", version.stdout)
        npm = shutil.which("npm")
        if npm and match and match[1] == "24" and tuple(map(int, match.groups())) >= (24, 22, 3):
            cli = (
                (node.parent / "node_modules/npm/bin/npm-cli.js")
                if WINDOWS
                else Path(npm).resolve()
            )
            if cli.name == "npm-cli.js" and cli.is_file():
                return node, cli

    system = {"darwin": "darwin", "linux": "linux", "win32": "win"}.get(sys.platform)
    if not system:
        raise ValueError("Install Node 24 with npm on this platform")
    tag = f"node-v{NODE}-{system}-{architecture()}"
    target = root / tag
    node = target / ("node.exe" if WINDOWS else "bin/node")
    cli = target / (
        "node_modules/npm/bin/npm-cli.js" if WINDOWS else "lib/node_modules/npm/bin/npm-cli.js"
    )
    if not target.exists():
        print(f"Preparing private Node {NODE} and npm ...", flush=True)
        url = f"https://nodejs.org/dist/v{NODE}/"
        filename = tag + (".zip" if WINDOWS else ".tar.gz")
        with urllib.request.urlopen(url + "SHASUMS256.txt", timeout=30) as response:
            sums = {
                f: sha
                for sha, f in (
                    line.split() for line in response.read().decode().splitlines() if line
                )
            }
        if filename not in sums:
            raise ValueError("No official Node build for this platform")
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            archive = Path(tmp) / filename
            download(url + filename, archive, sums[filename])
            stage = Path(tmp) / "node"
            unpack(archive, stage)
            if not WINDOWS:
                for exe in ("npm", "npx"):
                    (stage / "bin" / exe).symlink_to(f"../lib/node_modules/npm/bin/{exe}-cli.js")
            stage.rename(target)
    if not node.is_file() or not cli.is_file():
        raise ValueError(f"Incomplete Node install in {target}")
    return node, cli


def install_agy(stage, entry):
    system = {"darwin": "darwin", "linux": "linux", "win32": "windows"}.get(sys.platform)
    arch = "amd64" if architecture() == "x64" else "arm64"
    base = "https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/"
    with urllib.request.urlopen(f"{base}{system}_{arch}.json", timeout=30) as f:
        release = json.load(f)
    url = release["url"]
    if not release.get("sha512"):
        raise ValueError("Incomplete Antigravity release manifest")
    archive = stage / "download"
    download(url, archive, release["sha512"], "sha512")
    if url.endswith(".tar.gz"):
        with tarfile.open(archive, "r:gz") as tar, entry.open("wb") as out:
            binary = next(
                (f for f in tar if f.isfile() and Path(f.name).name == "antigravity"), None
            )
            if not binary:
                raise ValueError("Unexpected Antigravity archive")
            shutil.copyfileobj(tar.extractfile(binary), out)
        archive.unlink()
    elif url.endswith(".zip"):
        with zipfile.ZipFile(archive) as z, entry.open("wb") as out:
            binary = next(
                (f for f in z.namelist() if Path(f).name.lower() in ("antigravity.exe", "agy.exe")),
                None,
            )
            if not binary:
                raise ValueError("Unexpected Antigravity ZIP")
            with z.open(binary) as src:
                shutil.copyfileobj(src, out)
        archive.unlink()
    else:
        archive.rename(entry)
    entry.chmod(0o755)


def install_node_cli(name, root, stage, node, npm, env):
    env.update(
        npm_config_cache=str(root / "npm-cache"),
        npm_config_update_notifier="false",
        npm_config_audit="false",
        npm_config_fund="false",
        npm_config_fetch_retries="2",
    )
    env["PATH"] = str(node.parent) + os.pathsep + env["PATH"]

    def execute(args, cwd=stage):
        subprocess.run(
            [str(node), *map(str, args)], cwd=cwd, env=env, stdin=subprocess.DEVNULL, check=True
        )

    package = "pnpm@10.33.2" if name == "zcode" else "@".join(PACKAGES[name][:2])
    if name == "minimax":
        # npm only accepts the --allow-scripts flag for global installs.
        policy = {
            "private": True,
            "allowScripts": {"@minimax-ai/code": True, "better-sqlite3": True},
        }
        (stage / "package.json").write_text(json.dumps(policy), encoding="utf-8")
    execute(
        [
            npm,
            "install",
            "--prefix",
            stage,
            "--no-save",
            "--package-lock=false",
            "--include=optional",
            "--prefer-offline",
            package,
        ]
    )
    if name == "zcode":
        archive = stage / "source.zip"
        download(f"https://codeload.github.com/zai-org/ZCode/zip/{ZCODE}", archive)
        source = stage / "zcode"
        unpack(archive, source)
        archive.unlink()
        pnpm = stage / "node_modules/pnpm/bin/pnpm.cjs"
        # Only build the headless CLI. The full workspace also installs desktop drivers
        # and downloads native packages for platforms other than this computer.
        workspace = source / "pnpm-workspace.yaml"
        workspace.write_text(
            re.sub(
                r"(?ms)^supportedArchitectures:.*?(?=^allowBuilds:)",
                "",
                workspace.read_text(encoding="utf-8"),
            ),
            encoding="utf-8",
        )
        env.update(ELECTRON_SKIP_BINARY_DOWNLOAD="1", HUSKY="0", CI="true")
        env["PATH"] = str(stage / "node_modules/.bin") + os.pathsep + env["PATH"]
        execute(
            [
                pnpm,
                "--filter",
                "@zcode/cli...",
                "install",
                "--prefer-offline",
                "--frozen-lockfile",
                "--ignore-scripts",
            ],
            source,
        )
        execute([pnpm, "--filter", "@zcode/cli...", "build"], source)


def install_claude(executable):
    system = sys.platform
    if system not in ("linux", "darwin", "win32"):
        raise ValueError("Claude Code needs macOS, Linux or Windows")
    target = f"{system}-{architecture()}"
    if system == "linux" and (
        platform.libc_ver()[0] == "musl" or any(Path("/lib").glob("ld-musl-*.so.1"))
    ):
        target += "-musl"
    base = f"https://downloads.claude.ai/claude-code-releases/{CLAUDE}"
    with urllib.request.urlopen(base + "/manifest.json", timeout=30) as response:
        release = json.load(response)
    info = release["platforms"].get(target)
    if not info or release["version"] != CLAUDE or info["binary"] != executable.name:
        raise ValueError(f"No matching Claude Code release for {target}")
    download(f"{base}/{target}/{executable.name}", executable, info["checksum"])
    executable.chmod(0o755)


def version_of(command):
    with tempfile.TemporaryDirectory() as tmp:
        env = clean_env(Path(tmp))
        env["PATH"] = str(Path(command[0]).parent) + os.pathsep + env["PATH"]
        p = subprocess.run(
            [*command, "--version"],
            check=False,
            cwd=tmp,
            env=env,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=60,
            text=True,
            errors="replace",
        )
    value = (p.stdout or p.stderr).strip()
    if p.returncode or not value:
        raise ValueError(
            f"Cannot start {Path(command[-1]).name}. Check its installation with --version."
        )
    return value.splitlines()[0][:150]


def cache_root():
    return Path(
        os.getenv("INVERSEWORLD_TOOLS_DIR") or Path(__file__).resolve().parents[1] / ".harness"
    ).resolve()


@lru_cache(maxsize=1)
def mac_image_libs():
    """Optional read-only packages for the system Python inside a per-question sandbox."""
    root = cache_root()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    python = ["/usr/bin/python3", "-B"]
    target = None
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        env = clean_env(Path(tmp) / "home")
        try:
            tag = subprocess.check_output(
                [*python, "-I", "-c", "import sys; print(sys.implementation.cache_tag)"],
                env=env,
                cwd=tmp,
                text=True,
                timeout=20,
            ).strip()
            target = root / f"image-tools-{tag}-{platform.machine()}"
            if not target.is_dir():
                print("Preparing Pillow and NumPy for local image tools ...", flush=True)
                stage = Path(tmp) / "packages"
                subprocess.run(
                    [
                        *python,
                        "-I",
                        "-m",
                        "pip",
                        "--isolated",
                        "install",
                        "--no-cache-dir",
                        "--timeout",
                        "60",
                        "--retries",
                        "2",
                        "--disable-pip-version-check",
                        "--only-binary=:all:",
                        "--no-deps",
                        "--no-compile",
                        "--target",
                        str(stage),
                        "Pillow>=10,<13",
                        "numpy>=1.26,<3",
                    ],
                    env=env,
                    cwd=tmp,
                    check=True,
                    timeout=240,
                    capture_output=True,
                )
                if not target.exists():
                    stage.rename(target)
            return str(target)
        except (OSError, subprocess.SubprocessError):
            if target and target.is_dir():  # Another runner may have finished the installation.
                return str(target)
            print(
                "Optional Python image libraries unavailable. The system sips command is available.",
                file=sys.stderr,
            )
            return None


def media_tools():
    """Make ffmpeg discoverable for local agents with audio/video, without altering the host PATH."""
    # Homebrew builds can depend on libraries outside the job read allow-list.
    if sys.platform != "darwin" and shutil.which("ffmpeg"):
        return None
    root = cache_root()
    target = root / "media-tools"
    executable = target / ("ffmpeg.exe" if WINDOWS else "ffmpeg")
    if executable.is_file():
        return str(target)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        try:
            import imageio_ffmpeg

            source = Path(imageio_ffmpeg.get_ffmpeg_exe())
        except (ImportError, RuntimeError):
            print("Preparing FFmpeg for local audio/video tools ...", flush=True)
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "--isolated",
                    "install",
                    "--no-cache-dir",
                    "--disable-pip-version-check",
                    "--only-binary=:all:",
                    "--no-deps",
                    "--target",
                    tmp,
                    "imageio-ffmpeg>=0.6,<1",
                ],
                env=clean_env(stage / "home"),
                cwd=stage,
                check=True,
            )
            source = next((stage / "imageio_ffmpeg/binaries").glob("ffmpeg-*"), None)
            if not source:
                raise ValueError("Install FFmpeg on PATH for this platform.")
        staged_bin = stage / "bin"
        staged_bin.mkdir()
        dst = staged_bin / executable.name
        shutil.copyfile(source, dst)
        dst.chmod(0o755)
        subprocess.run([str(dst), "-version"], check=True, capture_output=True, timeout=20)
        if not target.exists():
            staged_bin.rename(target)
    return str(target)


def managed_entry(name):
    """Version and relative entry point shared by installation and OS confinement."""
    if name in PACKAGES:
        package, tag, script = PACKAGES[name]
        entry = Path("node_modules") / package / script
    elif name == "claude":
        tag, entry = CLAUDE, Path("claude.exe" if WINDOWS else "claude")
    elif name == "zcode":
        tag, entry = ZCODE[:12], Path("zcode/apps/zcode-cli/packages/cli/dist/zcode.cjs")
    else:
        tag, entry = "release", Path("agy.exe" if WINDOWS else "agy")
    return tag, entry


def resolve(name):
    """Find the requested profile or install only it. No API key required."""
    root = cache_root()
    binary = HARNESSES[name].binary
    tag, entry = managed_entry(name)
    target = root / f"{binary}-{tag}"
    # The macOS sandbox grants read access only to the selected managed CLI tree.
    managed = name == "claude" or (name != "antigravity" and sys.platform == "darwin")
    installed = None if managed else shutil.which(binary)
    if (
        not target.exists()
        and installed
        and Path(installed).suffix.lower() not in (".cmd", ".bat")
        and Path(installed).is_absolute()
    ):
        try:
            return [installed], version_of([installed])
        except (ValueError, OSError, subprocess.TimeoutExpired):
            pass
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    runtime = node_runtime(root) if name not in ("antigravity", "claude") else None
    prefix = [str(runtime[0])] if runtime else []
    if not target.exists():
        print(f"Installing {HARNESSES[name].label} ({tag}) in {root} ...", flush=True)
        with tempfile.TemporaryDirectory(dir=root) as temp:
            stage = Path(temp) / "install"
            stage.mkdir()
            if name == "antigravity":
                install_agy(stage, stage / entry)
            elif name == "claude":
                install_claude(stage / entry)
            else:
                home = Path(temp) / "home"
                home.mkdir()
                install_node_cli(name, root, stage, *runtime, clean_env(home))
            if not (stage / entry).is_file():
                raise ValueError(f"Missing installed {binary} executable")
            version_of([*prefix, str(stage / entry)])
            stage.rename(target)
    command = [*prefix, str(target / entry)]
    return command, version_of(command)
