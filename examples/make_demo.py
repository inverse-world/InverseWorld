"""Make a synthetic, single-image example for trying the runner without benchmark data."""

import json
import struct
import zlib
from pathlib import Path


def chunk(name, payload):
    return (
        struct.pack(">I", len(payload))
        + name
        + payload
        + struct.pack(">I", zlib.crc32(name + payload))
    )


def make_demo(root):
    dataset, scoring = root / "demo", root / "demo-scoring"
    if dataset.exists() or scoring.exists():
        raise ValueError(
            f"Demo directories already exist in {root}. Reuse them or choose another directory."
        )
    (dataset / "media").mkdir(parents=True)
    (scoring / "private").mkdir(parents=True)

    # Two color patches. The demo exercises file handling, not benchmark difficulty.
    header = struct.pack(">IIBBBBB", 256, 128, 8, 2, 0, 0, 0)
    line = bytes([0]) + bytes([255, 0, 0]) * 128 + bytes([0, 0, 255]) * 128
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(line * 128))
        + chunk(b"IEND", b"")
    )
    (dataset / "media/example.png").write_bytes(png)
    for folder in (dataset, scoring):
        (folder / "version.txt").write_text("synthetic-v1\n", encoding="utf-8")

    question = {
        "question_id": "demo",
        "prompt": "Which half of the image is blue? End with LEFT or RIGHT.",
        "media": ["media/example.png"],
    }
    label = {
        "question_id": "demo",
        "prompt": question["prompt"],
        "answer": "RIGHT",
        "difficulty": "easy",
        "rubric": "Exact final line.",
    }
    (dataset / "questions.jsonl").write_text(json.dumps(question) + "\n", encoding="utf-8")
    (scoring / "private/labels.jsonl").write_text(json.dumps(label) + "\n", encoding="utf-8")
    (scoring / "private/rules.json").write_text(
        json.dumps({"demo": {"type": "literal"}}) + "\n", encoding="utf-8"
    )
    (scoring / "private/rubric_version.txt").write_text("synthetic-v1\n", encoding="utf-8")
    (scoring / "private/policy.json").write_text(
        json.dumps({"engine": "rules-3", "rubric_version": "synthetic-v1"}) + "\n", encoding="utf-8"
    )
    print(f"Example inputs in {dataset}. Offline grading files in {scoring}.")


if __name__ == "__main__":
    try:
        make_demo(Path("data"))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
