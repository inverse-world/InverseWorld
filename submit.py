"""Bundle a finished participant run. Never copy the project or an entire run tree."""

import argparse
import json
import sys
import tempfile
import zipfile
from pathlib import Path

from bench.common import read_jsonl, video_task


def submit(folder, data=Path("data/evaluation")):
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    questions = list(read_jsonl(data / "questions.jsonl"))
    ids = [q["question_id"] for q in questions]
    videos = {q["question_id"] for q in questions if video_task(q)}
    if config.get("dataset_version") != (data / "version.txt").read_text(encoding="utf-8").strip():
        raise ValueError("This run belongs to a different dataset version.")
    trial_count = config["trials"]
    selected = config["question_ids"]
    if (
        not selected
        or len(set(selected)) != len(selected)
        or not set(selected) <= set(ids)
        or type(trial_count) is not int
        or trial_count < 1
    ):
        raise ValueError("Invalid trial count or selection.")
    expected = {(qid, n) for n in range(1, trial_count + 1) for qid in selected}
    files = ["config.json", "inputs.json", "responses.jsonl", "summary.json"]
    if (folder / "errors.jsonl").exists():
        files.append("errors.jsonl")
    for row in read_jsonl(folder / "responses.jsonl"):
        qid, n = row["question_id"], row["trial"]
        if (
            (qid, n) not in expected
            or not row["raw_response"].strip()
            or row["status"] != "success"
        ):
            raise ValueError(f"Unexpected or duplicate response for {qid}, round {n}.")
        expected.remove((qid, n))
        for item in row.get("output_files", []):
            allowed = (
                (f"outputs/{qid}/{n}/001.mp4",)
                if qid in videos
                else (f"outputs/{qid}/{n}/001.png", f"outputs/{qid}/{n}/002.png")
            )
            if item not in allowed:
                raise ValueError("Unexpected media path. Check " + qid)
            files.append(item)
    if expected:
        raise ValueError(
            f"Run incomplete ({len(expected)} missing). Resume with the original command."
        )
    # Only transport run metadata. Grading may have added review details to the summary.
    summary_fields = ("run_name", "model", "api_model", "harness", "reasoning_effort")
    public_summary = {k: summary[k] for k in summary_fields if k in summary}
    public_summary.update(
        status="ready_for_scoring",
        answered=len(selected) * trial_count,
        expected=len(selected) * trial_count,
        missing=[],
        complete=False,
    )

    if summary.get("output_warnings"):
        print(
            "Check output_warnings in summary.json and note the affected question IDs and rounds."
        )
    output = Path("submissions") / (folder.name + ".zip")
    output.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        target = Path(tmp) / "submission.zip"
        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for rel in files:
                if rel == "summary.json":
                    z.writestr(
                        folder.name + "/" + rel,
                        json.dumps(public_summary, ensure_ascii=False) + "\n",
                    )
                    continue
                source = folder / rel
                if source.resolve() != folder.resolve() / rel or not source.is_file():
                    raise ValueError("Missing file or unsafe path: " + rel)
                z.write(source, folder.name + "/" + rel)
        target.replace(output)
    print(f"Result ZIP saved locally at {output}. ")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", nargs="?", type=Path, help="One completed runs/<model+harness> directory"
    )
    parser.add_argument("--data", type=Path, default=Path("data/evaluation"))
    args = parser.parse_args()
    folders = (
        [args.folder] if args.folder else [p.parent for p in Path("runs").glob("*/summary.json")]
    )
    if len(folders) != 1:
        parser.error("Provide one result folder, e.g. python3 submit.py runs/<folder>")
    try:
        submit(folders[0], args.data)
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(f"Error: {exc}")
