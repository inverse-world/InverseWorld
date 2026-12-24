"""Small file utilities shared by the runner and the offline scorer."""

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


def read_jsonl(path):
    with path.open(encoding="utf-8-sig") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                yield json.loads(line)
            except ValueError:
                raise ValueError(f"{path}:{line_no}: invalid JSON") from None


def atomic(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def write_json(path, obj):
    atomic(path, json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def write_jsonl(path, rows):
    atomic(
        path, "".join(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n" for row in rows)
    )


def read_questions(root, ids=None):
    questions = {}
    for item in read_jsonl(root / "questions.jsonl"):
        qid = item["question_id"]
        if (
            not isinstance(qid, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", qid)
            or qid in questions
        ):
            raise ValueError("Invalid or duplicate question_id")
        if not isinstance(item["prompt"], str) or not item["prompt"].strip():
            raise ValueError(f"{qid}: missing English prompt")
        if not isinstance(item["media"], list) or not item["media"]:
            raise ValueError(f"{qid}: missing media")
        questions[qid] = item
    if ids is not None:
        if len(set(ids)) != len(ids) or not set(ids) <= set(questions):
            raise ValueError("Unknown or duplicate --ids")
        questions = {k: questions[k] for k in ids}
    if not questions:
        raise ValueError("No questions selected")
    media_root = root.resolve() / "media"
    if media_root.is_symlink():
        raise ValueError("Use a local media folder, not a symbolic link")
    for qid, q in questions.items():
        for path in q["media"]:
            if (
                not isinstance(path, str)
                or not path.startswith("media/")
                or ".." in Path(path).parts
                or "\\" in path
            ):
                raise ValueError(f"{qid}: media must use a relative path under media/")
            file = (root / path).resolve()
            if media_root not in file.parents or not file.is_file() or not file.stat().st_size:
                raise ValueError(f"{qid}: missing, empty or unsafe input file")
    return questions


def input_manifest(root, questions):
    # Preserve prompt, input order, file size and modification time for safe resume.
    return {
        qid: {
            "prompt": q["prompt"],
            "media": [
                [p, (root / p).stat().st_size, (root / p).stat().st_mtime_ns] for p in q["media"]
            ],
        }
        for qid, q in questions.items()
    }


def load_env(path=Path(".env")):
    # Keep previous installations working. Environment settings outrank .env.
    legacy = "WOWBENCH_"
    prefix = "INVERSEWORLD_"
    for name, value in list(os.environ.items()):
        if name.startswith(legacy):
            os.environ.setdefault(prefix + name[len(legacy) :], value)
    if not path.is_file():
        return
    previous = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, sep, value = line.partition("=")
        if not sep or not re.fullmatch(r"[A-Z][A-Z0-9_]*", name.strip()):
            raise ValueError("Invalid .env line. Use NAME=value")
        name = name.strip()
        value = value.strip().strip("'\"")
        if name.startswith(legacy):
            previous[prefix + name[len(legacy) :]] = value
        elif name.startswith(prefix) or name in {
            "HF_TOKEN",
            "GEMINI_API_KEY",
            "KIMI_MODEL_API_KEY",
            "DASHSCOPE_API_KEY",
            "MINIMAX_API_KEY",
            "DEEPSEEK_API_KEY",
            "ZCODE_API_KEY",
            "TOKENHUB_API_KEY",
        }:
            os.environ.setdefault(name, value)
    for name, value in previous.items():
        os.environ.setdefault(name, value)


def endpoint(url):
    u = urlsplit(url)
    if (
        u.username is not None
        or u.password is not None
        or u.query
        or u.fragment
        or not u.hostname
        or any(c.isspace() for c in url)
        or (
            u.scheme != "https"
            and not (u.scheme == "http" and u.hostname in {"localhost", "127.0.0.1", "::1"})
        )
    ):
        raise ValueError(
            "Use an HTTPS base URL without credentials, query or fragment (HTTP only on localhost)"
        )
    return url.rstrip("/")


class CallError(Exception):
    """Only non-sensitive, controlled diagnostics are allowed in run logs."""

    def __init__(self, detail, retryable=False, fatal=False):
        super().__init__(detail)
        self.retryable = retryable
        self.fatal = fatal


def video_task(question):
    return "one simulated video" in question["prompt"].casefold()


def save_video(work, destination, result):
    """Keep a single local export before cleanup. Never follow paths provided by the model."""
    work = work.resolve()
    directory = work / "outputs"
    candidates = []
    if directory.is_dir() and not directory.is_symlink():
        candidates.extend(x for x in directory.iterdir() if x.suffix.lower() == ".mp4")
    candidates.extend(
        x for x in work.iterdir() if x.suffix.lower() == ".mp4" and x.name in result["raw_response"]
    )
    if len(candidates) > 1:
        referenced = [
            p for p in candidates if p.relative_to(work).as_posix() in result["raw_response"]
        ]
        if len(referenced) == 1:
            candidates = referenced
    if len(candidates) != 1:
        result.setdefault("output_warnings", []).append(
            "No unique submitted MP4 in outputs or task root"
        )
        return
    src = candidates[0]
    if (
        src.resolve() != src
        or not src.is_file()
        or src.stat().st_nlink != 1
        or not 24 <= src.stat().st_size <= 256 * 1024 * 1024
    ):
        result.setdefault("output_warnings", []).append("Unsafe or unsupported MP4")
        return
    with src.open("rb") as f:
        if f.read(12)[4:8] != b"ftyp":
            result.setdefault("output_warnings", []).append("Unrecognized MP4")
            return
    root = destination.parents[2].resolve()
    target = destination / "001.mp4"
    relative = target.relative_to(destination.parents[2])
    if target.resolve() != root / relative or target.is_symlink():
        raise ValueError("Unsafe video destination")
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        new = Path(tmp) / "recording.mp4"
        shutil.copyfile(src, new)
        new.replace(target)
    result.setdefault("output_files", []).append(relative.as_posix())
