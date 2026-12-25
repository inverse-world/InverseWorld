"""Fetch model inputs and grading data at different stages of a run."""

import re
import tempfile
from pathlib import Path

from .common import read_questions

DATASET_ID = "CongminZ/InverseWorld"

# Older input-only releases have no revision marker. Pin their matching annotations.
LEGACY_RELEASES = {"en-20261222-r1743": "ebb14621508b4be4901819779fe70dc8e6a72280"}
REVISION_FILE = ".inverseworld-revision"
ANNOTATIONS = ("answers.jsonl", "rubrics.jsonl", "rules.json", "policy.json", "rubric_version.txt")


def _fetch(folder, revision, *, grading=False):
    try:
        from huggingface_hub import HfApi, snapshot_download
    except ImportError:
        raise ValueError(
            "Install the downloader with: python -m pip install -r requirements.txt"
        ) from None

    files = ["version.txt", "questions.jsonl"]
    if grading:
        files.extend(f"annotations/{name}" for name in ANNOTATIONS)
    else:
        files.append("media/**")
    stage = "grading files" if grading else "inputs"
    print(f"Downloading {DATASET_ID} {stage} ({revision or 'main'}) ...", flush=True)
    try:
        if not revision or not re.fullmatch("[a-f0-9]{40}", revision):
            revision = HfApi().dataset_info(DATASET_ID, revision=revision).sha
        if not revision:
            raise ValueError("Cannot resolve the Hub revision")
        snapshot_download(
            repo_id=DATASET_ID,
            repo_type="dataset",
            revision=revision,
            local_dir=folder,
            allow_patterns=files,
        )
        return revision
    except Exception as exc:  # noqa: BLE001 — never forward raw HTTP diagnostics to the runner
        status = getattr(getattr(exc, "response", None), "status_code", None)
        hint = f"HTTP {status}" if status else type(exc).__name__
        raise ValueError(
            f"Cannot download {DATASET_ID} {stage} ({hint}). Check the network, dataset revision and access. "
            "For private access use 'hf auth login' or HF_TOKEN with read permission. "
            "You can also pass --data pointing to a local copy"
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
        resolved = _fetch(source, revision)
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
        if resolved:
            (ready / REVISION_FILE).write_text(resolved + "\n", encoding="utf-8")
        if root.exists():
            root.rmdir()  # Only an empty destination can be replaced.
        ready.rename(root)
    print(f"Saved {len(questions)} questions ({version}) to {root}.")


def grading_revision(root, cfg):
    """Keep local/custom datasets offline and score Hub runs at their input revision."""
    marker = root / REVISION_FILE
    local = marker.read_text(encoding="utf-8").strip() if marker.is_file() else None
    saved = cfg.get("hf_revision")
    if saved and local and saved != local:
        raise ValueError("Run and inputs refer to different Hub revisions")
    revision = saved or local or LEGACY_RELEASES.get(cfg["dataset_version"])
    if revision is not None and not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Invalid Hub revision")
    return revision
