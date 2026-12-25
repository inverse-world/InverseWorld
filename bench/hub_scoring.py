"""Fetch the matching answer key only after the last saved response."""

import json
import tempfile
from pathlib import Path

from . import dataset
from .common import load_env, read_jsonl, write_json, write_jsonl
from .score import read_responses, summarize, unique_fields


def indexed(path):
    rows = {}
    for row in read_jsonl(path):
        key = row["question_id"]
        if not key or key in rows:
            raise ValueError(f"Invalid or duplicate question ID in {path.name}")
        rows[key] = row
    return rows


def prepare_scoring(source, inputs, cfg, media):
    """Adapt the split Hub files to the existing local rules-3 format."""
    annotations = source / "annotations"
    for f in [
        source / "version.txt",
        source / "questions.jsonl",
        *(annotations / n for n in dataset.ANNOTATIONS),
    ]:
        if not f.is_file() or f.resolve() != f:
            raise ValueError(f"Missing or unsafe grading file: {f.name}")
    version = (source / "version.txt").read_text(encoding="utf-8").strip()
    if version != cfg["dataset_version"]:
        raise ValueError("Grading files and run use different dataset versions")
    questions = indexed(source / "questions.jsonl")
    answers = indexed(annotations / "answers.jsonl")
    rubrics = indexed(annotations / "rubrics.jsonl")
    rules = json.loads(
        (annotations / "rules.json").read_text(encoding="utf-8"), object_pairs_hook=unique_fields
    )
    if not (questions.keys() == answers.keys() == rubrics.keys() == rules.keys()):
        raise ValueError("Questions, references, rubrics and rules must cover the same IDs")

    labels = []
    for qid in cfg["question_ids"]:
        if qid not in questions or qid not in inputs:
            raise ValueError(f"Missing question: {qid}")
        q = questions[qid]
        recorded = inputs[qid]
        if q["prompt"].strip() != recorded["prompt"].strip() or q["media"] != [
            m[0] for m in recorded["media"]
        ]:
            raise ValueError(f"Prompt or media order changed for {qid}")
        labels.append(
            {
                "question_id": qid,
                "prompt": q["prompt"],
                "answer": answers[qid]["answer"],
                "difficulty": rubrics[qid]["difficulty"],
                "rubric": rubrics[qid]["rubric"],
            }
        )
    private = source / "private"
    private.mkdir()
    for name in ("rules.json", "policy.json", "rubric_version.txt"):
        (annotations / name).rename(private / name)
    write_jsonl(private / "labels.jsonl", labels)
    write_json(private / "media.local.json", {"evaluation": str(media.resolve())})


def score_from_hub(folder, media, *, rules_only):
    cfg = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    answers, wanted = read_responses(folder, cfg)
    if len(answers) != len(wanted):
        raise ValueError("Finish all selected questions and rounds before fetching grading files")
    inputs = json.loads((folder / "inputs.json").read_text(encoding="utf-8"))
    revision = dataset.grading_revision(media, cfg)
    if not revision:
        raise ValueError("For a custom dataset, pass --data with its local scoring package")
    load_env()
    with tempfile.TemporaryDirectory(prefix="inverseworld-grading-") as tmp:
        source = Path(tmp).resolve()
        dataset._fetch(source, revision, grading=True)
        prepare_scoring(source, inputs, cfg, media)
        return summarize(folder, source, rules_only=rules_only, hf_revision=revision)
