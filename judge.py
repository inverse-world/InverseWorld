"""Optional, post-scoring review of unresolved InverseWorld submissions."""

import argparse
import base64
import csv
import json
import math
import os
import re
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

from bench.artifact_rules import regular
from bench.common import CallError, endpoint, load_env, write_json
from bench.gateway import Gateway
from bench.score import csv_safe, read_responses, read_reviews, save_csv, unique_fields

PROMPT = Path(__file__).resolve().parent / "docs/judge-prompt.md"
COLUMNS = [
    "question_id",
    "trial",
    "score",
    "reviewer_type",
    "review_detail",
    "run_name",
    "rubric_version",
]


def load(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)


def verdict(data, case_id):
    if not isinstance(data, dict) or set(data) != {"case_id", "status", "score", "reason"}:
        raise ValueError(f"{case_id}: invalid verdict fields")
    reason = data["reason"]
    if data["case_id"] != case_id or not isinstance(reason, str) or not reason.strip():
        raise ValueError(f"{case_id}: check ID and reason")
    value = data["score"]
    if data["status"] == "needs_review" and value is None:
        return data
    if (
        data["status"] == "scored"
        and type(value) in (int, float)
        and math.isfinite(value)
        and 0 <= value <= 1
    ):
        return data
    raise ValueError(f"{case_id}: invalid score or status")


def pending(run):
    """Use the pending list and the unescaped, original response. Never send old decisions."""
    cfg = load(run / "config.json")
    responses, wanted = read_responses(run, cfg)
    if len(responses) != len(wanted):
        raise ValueError("Finish all answers before exporting cases")
    inputs = load(run / "inputs.json")
    report = load(run / "summary.json")
    if not report.get("rules_only"):
        raise ValueError("First score the completed run with --rules-only")
    with (run / "pending.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    items = {}
    for row in rows:
        q, trial = row["question_id"], int(row["trial"])
        key = (q, trial)
        response = responses[key]
        if (
            key in items
            or row["run_name"] != report["run_name"]
            or row["rubric_version"] != (report["rubric_version"] or "")
            or row["answer"] != csv_safe(response["raw_response"])
        ):
            raise ValueError("Inconsistent pending.csv. Recompute rule scores first")
        items[key] = (row, inputs[q], response)
    if len(items) != report["pending"]:
        raise ValueError("Incomplete pending list")
    return items


def unescape_csv(value):
    # Undo the spreadsheet formula guard used by save_csv.
    return value[1:] if value.startswith("'") and csv_safe(value[1:]) == value else value


def packet(case_id, row, inputs, response):
    # Redact local account paths embedded in file links. Do not open model-provided links.
    text = re.sub(
        r"(?:/Users/|/home/|[A-Za-z]:\\Users\\)[^\s)\]]+",
        "[local-file-link]",
        response["raw_response"],
    )
    submitted = [
        f"submission_{i}{Path(rel).suffix.lower()}"
        for i, rel in enumerate(response.get("output_files", []), 1)
    ]
    references = []
    if any(name.endswith(".png") for name in submitted):
        clips = [rel for rel, *_ in inputs["media"] if rel.lower().endswith(".mp4")]
        references = [f"original_last_frame_{i}.png" for i in range(1, len(clips) + 1)]
    payload = {
        "case_id": case_id,
        "question": inputs["prompt"],
        "reference": unescape_csv(row["reference"]),
        "rubric": unescape_csv(row["rubric"]),
        "submission": text,
        "submitted_files": submitted,
        "reference_files": references,
    }
    if row.get("reference_states"):
        payload["reference_states"] = json.loads(row["reference_states"])
    return payload


def prepare_media(run, folder, data, row, inputs, response, case):
    """Use collector paths, never paths appearing in free text."""
    q, trial = row["question_id"], row["trial"]
    if response.get("output_warnings"):
        raise ValueError(f"{q}: incomplete export, inspect the original submission first")
    paths = response.get("output_files", [])
    if not paths and row.get("files"):
        raise ValueError(f"{q}: external evidence requires separate verification")
    for rel, name in zip(paths, case["submitted_files"]):
        if not re.fullmatch(
            rf"outputs/{re.escape(q)}/{trial}/[\w.-]+\.(?:png|mp4)", rel, re.IGNORECASE
        ):
            raise ValueError(f"{q}: unsupported output path")
        source = regular(run, rel)
        shutil.copyfile(source, folder / name)
    if case["reference_files"]:
        import cv2

        from bench.visual_rules import last_frame

        clips = [p for p, *_ in inputs["media"] if p.lower().endswith(".mp4")]
        for rel, name in zip(clips, case["reference_files"]):
            frame = last_frame(regular(data, rel))
            if not cv2.imwrite(str(folder / name), frame):
                raise ValueError("Could not save reference frame")


def export(run, data):
    items = pending(run)
    if not items:
        print("No pending cases.")
        return
    destination = run / "judge"
    if destination.exists():
        raise ValueError("Existing judge folder. Resume it or archive it before a fresh export.")
    with tempfile.TemporaryDirectory(dir=run) as tmp:
        stage = Path(tmp) / "judge"
        index = {}
        for (q, trial), (row, inputs, response) in items.items():
            code = secrets.token_hex(8)
            folder = stage / code
            folder.mkdir(parents=True)
            case = packet(code, row, inputs, response)
            prepare_media(run, folder, data, row, inputs, response, case)
            write_json(folder / "case.json", case)
            shutil.copyfile(PROMPT, folder / "prompt.md")
            index[code] = {
                "question_id": q,
                "trial": trial,
                "run_name": row["run_name"],
                "rubric_version": row["rubric_version"],
            }
        write_json(stage / "index.json", index)
        stage.rename(destination)
    print(f"Exported {len(index)} cases under {destination}. Share one case directory at a time.")


def cases(run):
    directory = run / "judge"
    index = load(directory / "index.json")
    pending_rows = pending(run)
    seen = set()
    for code, item in index.items():
        if not re.fullmatch("[0-9a-f]{16}", code):
            raise ValueError("Invalid case ID")
        key = (item["question_id"], item["trial"])
        if key in seen or key not in pending_rows:
            raise ValueError("Stale or duplicate case. Check the original pending list.")
        seen.add(key)
        row, inputs, response = pending_rows[key]
        folder = directory / code
        case = load(folder / "case.json")
        if (
            item["rubric_version"] != row["rubric_version"]
            or item["run_name"] != row["run_name"]
            or case != packet(code, row, inputs, response)
            or (folder / "prompt.md").read_bytes() != PROMPT.read_bytes()
        ):
            raise ValueError(f"{code}: run, prompt or case changed")
        for name in case["submitted_files"] + case["reference_files"]:
            regular(folder, name)
        yield code, folder, item, case
    if len(seen) != len(pending_rows):
        raise ValueError("Missing cases in index")


def parts(folder, case):
    prompt = (folder / "prompt.md").read_text(encoding="utf-8")
    text = prompt + "\n\ncase.json\n" + json.dumps(case, ensure_ascii=False)
    result = [{"type": "text", "text": text}]
    for name in case["submitted_files"] + case["reference_files"]:
        if not re.fullmatch(r"(?:submission|original_last_frame)_\d+\.png", name):
            raise ValueError("Use a local reviewer for non-PNG attachments")
        image = regular(folder, name).read_bytes()
        if not image.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Invalid PNG attachment")
        url = "data:image/png;base64," + base64.b64encode(image).decode("ascii")
        result.extend(
            [{"type": "text", "text": name}, {"type": "image_url", "image_url": {"url": url}}]
        )
    return result


def remote(run, model, base, effort):
    load_env()
    key = os.getenv("INVERSEWORLD_JUDGE_API_KEY")
    if not key:
        raise ValueError("Set INVERSEWORLD_JUDGE_API_KEY for the selected judge endpoint")
    base = endpoint(base)
    config = {"model": model, "base_url": base, "reasoning_effort": effort}
    target = run / "judge/session.json"
    work = list(cases(run))
    if target.exists() and load(target) != config:
        raise ValueError("Use a fresh export to change the judge configuration")
    if not target.exists() and any((f / "verdict.json").exists() for _, f, _, _ in work):
        raise ValueError("Do not mix local verdicts and an API run")
    write_json(target, config)
    client = Gateway(key, base, model, effort, False, None)
    try:
        for code, folder, _, case in work:
            path = folder / "verdict.json"
            if path.exists():
                verdict(load(path), code)
                continue
            if any(not name.endswith(".png") for name in case["submitted_files"]):
                print(f"{code}: omitted from API review (non-PNG attachment)")
                continue
            response = client.ask(parts(folder, case))
            write_json(
                folder / "provider.json",
                {k: response.get(k) for k in ("resolved_model", "token_usage")},
            )
            obj = json.loads(response["raw_response"], object_pairs_hook=unique_fields)
            write_json(path, verdict(obj, code))
            print(f"{code}: {obj['status']}", flush=True)
    finally:
        client.close()


def apply(run):
    """Import only resolved verdicts. Existing human and AI decisions take precedence."""
    reviews = run / "reviews.csv"
    report = load(run / "summary.json")
    known = read_reviews(reviews, report["rubric_version"], report["run_name"])
    saved = {}
    columns = list(COLUMNS)
    if reviews.is_file():
        with reviews.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            columns = list(dict.fromkeys([*(reader.fieldnames or []), *COLUMNS]))
            for row in reader:
                key = row["question_id"], int(row["trial"])
                if key in saved:
                    raise ValueError("Duplicate reviews.csv entry")
                saved[key] = row
    added = remaining = 0
    for code, folder, item, _ in cases(run):
        path = folder / "verdict.json"
        key = (item["question_id"], item["trial"])
        if key in known:
            continue
        if not path.is_file():
            remaining += 1
            continue
        decision = verdict(load(path), code)
        if decision["status"] == "needs_review":
            remaining += 1
            continue
        saved[key] = {
            **saved.get(key, {}),
            **item,
            "score": decision["score"],
            "reviewer_type": "ai_review",
            "review_detail": decision["reason"],
        }
        added += 1
    if added:
        save_csv(reviews, columns, saved.values())
    print(
        f"Imported {added} reviews. Still unresolved: {remaining}. Re-score without --rules-only."
    )
    return 2 if remaining else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    prepare = commands.add_parser("export", help="Create private case directories from pending.csv")
    prepare.add_argument("--data", type=Path, default=Path("data/evaluation"))
    ask = commands.add_parser("run", help="Send exported cases to a chosen Chat Completions API")
    ask.add_argument("--model", required=True)
    ask.add_argument("--base-url", required=True)
    ask.add_argument("--effort")
    merge = commands.add_parser("apply", help="Merge verdicts into reviews.csv locally")
    for command in (prepare, ask, merge):
        command.add_argument("run", type=Path)
    args = parser.parse_args(argv)
    run = args.run.resolve()
    if args.action == "export":
        export(run, args.data.resolve())
    elif args.action == "run":
        remote(run, args.model, args.base_url, args.effort)
    else:
        return apply(run)
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, CallError) as exc:
        sys.exit(f"Judge error: {exc}")
