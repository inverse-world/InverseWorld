"""Fetch a complete set of InverseWorld inputs before starting a model or CLI."""

import tempfile
from pathlib import Path

from .common import read_questions

DATASET_ID = "CongminZ/InverseWorld"


def _fetch(folder, revision):
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        raise ValueError(
            "Install the downloader with: python -m pip install -r requirements.txt"
        ) from None

    print(f"Downloading {DATASET_ID} ({revision or 'main'}) from Hugging Face ...", flush=True)
    try:
        snapshot_download(
            repo_id=DATASET_ID,
            repo_type="dataset",
            revision=revision,
            local_dir=folder,
            allow_patterns=["questions.jsonl", "version.txt", "media/**"],
        )
    except Exception as exc:  # noqa: BLE001 — never forward raw HTTP diagnostics to the runner
        status = getattr(getattr(exc, "response", None), "status_code", None)
        hint = f"HTTP {status}" if status else type(exc).__name__
        raise ValueError(
            f"Cannot download {DATASET_ID} ({hint}). Check the network, dataset revision and access. "
            "For private access use 'hf auth login' or HF_TOKEN with read permission. "
            "You can also pass --data pointing to a local copy."
        ) from None


def _validate(root):
    for name in ("questions.jsonl", "version.txt"):
        file = root / name
        if not file.is_file() or file.is_symlink():
            raise ValueError(f"Missing or unsafe {name}. The dataset may not be published yet.")
    version = (root / "version.txt").read_text(encoding="utf-8").strip()
    if not version:
        raise ValueError("Empty dataset version")
    return version, read_questions(root)


def download(root, revision=None):
    """Install only referenced media. Leave existing inputs and interrupted runs intact."""
    if root.is_symlink() or (root.exists() and not root.is_dir()):
        raise ValueError(f"Choose a regular dataset directory with --data: {root}")
    if root.exists() and any(root.iterdir()):
        if revision or not (root / "questions.jsonl").is_file():
            raise ValueError(f"Will not overwrite {root}. Choose an empty directory with --data.")
        version, questions = _validate(root)
        print(f"Using local data at {root}: {len(questions)} questions ({version}).")
        return

    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".inverseworld-") as tmp:
        source, ready = Path(tmp) / "snapshot", Path(tmp) / "inputs"
        _fetch(source, revision)
        version, questions = _validate(source)
        files = {"questions.jsonl", "version.txt"}
        for item in questions.values():
            if set(item) != {"question_id", "prompt", "media"}:
                raise ValueError("Unexpected fields in the downloaded input package.")
            files.update(item["media"])
        for name in sorted(files):
            src = source / name
            if src.resolve() != source.resolve() / name:
                raise ValueError("Unexpected link in the downloaded files")
            dest = ready / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            src.rename(dest)
        if root.exists():
            root.rmdir()  # Only an empty destination can be replaced.
        ready.rename(root)
    print(f"Saved {len(questions)} questions ({version}) to {root}.")
