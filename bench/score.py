"""Recompute scores from raw model responses. No model calls or edits to raw data."""

import csv
import io
import json
import math
import re
import statistics
from decimal import ROUND_HALF_UP, Decimal

from .common import atomic, read_jsonl, write_json, write_jsonl
from .profiles import result_name


def norm(text):
    return " ".join(str(text).casefold().split())


def edit_similarity(a, b):
    a, b = norm(a), norm(b)
    n = max(len(a), len(b))
    if not n:
        raise ValueError("Missing reference")
    try:
        from rapidfuzz.distance import Levenshtein

        distance = Levenshtein.distance(a, b)
    except ImportError:
        # The standalone runner also works on a stock Python installation.
        row = list(range(len(b) + 1))
        for i, left in enumerate(a, 1):
            prev, row = row, [i]
            for j, right in enumerate(b, 1):
                row.append(min(prev[j] + 1, row[-1] + 1, prev[j - 1] + (left != right)))
        distance = row[-1]
    return float((Decimal(n - distance) / n).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def unique_fields(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("Duplicate field")
        data[key] = value
    return data


def grade(raw, label, rule):
    kind = rule.get("type", "manual")
    last = raw.strip().splitlines()[-1].strip()
    ref = label.get("answer", "")
    if kind == "manual" or ref is None or ref == "" or not label.get("rubric"):
        return None, "manual rubric or missing reference"
    if kind == "exact":
        return float(last == str(ref)), ""
    if kind == "aliases":
        accepted = [ref] + rule.get("aliases", [])
        return float(norm(last) in {norm(x) for x in accepted}), ""
    if kind == "json_fields":
        fields = rule["fields"]
        weights = [v["weight"] for v in fields.values()]
        if not math.isclose(sum(weights), 1.0) or min(weights) < 0:
            raise ValueError("Invalid field weights")
        text = raw.strip()
        fence = re.fullmatch(r"\x60{3}(?:json)?\s*(.*?)\s*\x60{3}", text, re.IGNORECASE | re.DOTALL)
        if fence:
            text = fence.group(1)
        try:
            obj = json.loads(text, object_pairs_hook=unique_fields)
        except ValueError:
            return 0.0, ""
        if not isinstance(obj, dict):
            return 0.0, ""
        points = 0.0
        for key, field in fields.items():
            value = obj.get(key)
            expected = field["value"]
            if field.get("ignore_case") and isinstance(value, str):
                value, expected = value.casefold(), expected.casefold()
            if type(value) is type(expected) and value == expected:
                points += field["weight"]
        return round(points, 12), ""
    if kind == "text_similarity":
        score = edit_similarity(ref, last)
        # Invalid multiple versions and unrelated content are semantic exclusions.
        note = "" if norm(ref) == norm(last) else "check off-topic text or multiple candidates"
        return score, note if rule.get("review_exceptions", True) else ""
    if kind == "numeric":
        try:
            x = float(last)
        except ValueError:
            return 0.0, ""
        return float(abs(x - float(ref)) <= rule.get("tolerance", 0)), ""
    raise ValueError(f"Unknown rule {kind}")


def csv_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def save_csv(path, columns, rows):
    output = io.StringIO(newline="")
    w = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    w.writeheader()
    for row in rows:
        w.writerow({k: csv_safe(v) for k, v in row.items()})
    atomic(path, "\ufeff" + output.getvalue())


def read_reviews(path, version=None, run_name=None):
    if not path.is_file():
        return {}
    entries = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if not row["score"].strip():
                continue
            if version and (
                row.get("rubric_version") != version or row.get("run_name") != run_name
            ):
                raise ValueError(
                    "Review refers to a different rubric or model. Use this run’s pending.csv."
                )
            key = row["question_id"], int(row["trial"])
            v = float(row["score"])
            if key in entries or not 0 <= v <= 1:
                raise ValueError(f"Duplicate or invalid review for {key}")
            # Keep an audit trail when an organizer delegates review to an AI.
            reviewer = (row.get("reviewer_type") or "human").strip()
            if reviewer not in {"human", "ai_review"}:
                raise ValueError(f"Invalid reviewer type for {key}")
            entries[key] = (v, reviewer, row.get("review_detail", ""))
    return entries


def metrics(scores, difficulty, trials):
    per_question = {q: statistics.mean(values) for q, values in scores.items()}

    def pct(values):
        values = list(values)
        return round(100 * statistics.mean(values), 4) if values else None

    out = {"Pass@1": pct(v == 1 for values in scores.values() for v in values)}
    if trials > 1:
        out[f"Pass@{trials}"] = pct(max(v) == 1 for v in scores.values())
        out[f"{trials}/{trials} Success"] = pct(min(v) == 1 for v in scores.values())
    out["Avg. Score"] = pct(per_question.values())
    for d in ("easy", "medium", "hard"):
        out[d.capitalize()] = pct(
            v == 1 for q, seq in scores.items() if difficulty.get(q) == d for v in seq
        )
    return out


def annotations(folder, answers, name):
    path = folder / "annotations.jsonl"
    entries = {}
    if path.is_file():
        for item in read_jsonl(path):
            key = item["question_id"], item["trial"]
            if (
                key not in answers
                or key in entries
                or item["run_name"] != name
                or item["raw_response"] != answers[key]["raw_response"]
            ):
                raise ValueError(f"Stale or misplaced annotation for {key}")
            entries[key] = item
    return entries


def load_rules(private, ids, version):
    """A versioned, data-only policy selects rules-3. No code is loaded from a run."""
    path = private / "rules.json"
    rules = (
        json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
        if path.is_file()
        else {}
    )
    policy = private / "policy.json"
    if not policy.is_file():
        legacy = {"exact", "aliases", "numeric", "text_similarity", "json_fields", "manual"}
        if any(rules.get(q, {}).get("type", "manual") not in legacy for q in ids):
            raise ValueError("Missing private/policy.json for the automatic scorer")
        return "generic-v1", rules
    settings = json.loads(policy.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if (
        settings.get("engine") != "rules-3"
        or not version
        or settings.get("rubric_version") != version
    ):
        raise ValueError("Incompatible scoring engine or rubric version")
    for qid in ids:
        item = rules.get(qid)
        if not item or not item.get("type"):
            raise ValueError(f"Missing scoring rule for {qid}")
        defaults = settings.get("types", {}).get(item["type"], {})
        mode = settings.get("modes", {}).get(item.get("mode"), {})
        parser = settings.get("parsers", {}).get(item.get("parser"), {})
        if item.get("parser") and not parser:
            raise ValueError(f"Missing private parser profile for {qid}")
        rules[qid] = {**defaults, **mode, **parser, **item}
    return "rules-3", rules


def read_responses(folder, cfg):
    ids, trials = cfg["question_ids"], cfg["trials"]
    if not ids or len(set(ids)) != len(ids) or type(trials) is not int or trials < 1:
        raise ValueError("Invalid question set or trial count")
    answers = {}
    wanted = [(q, n) for q in ids for n in range(1, trials + 1)]
    allowed = set(wanted)
    for row in read_jsonl(folder / "responses.jsonl"):
        key = row["question_id"], row["trial"]
        if key not in allowed or key in answers or type(key[1]) is not int:
            raise ValueError(f"Unknown or duplicate response {key}")
        if row["status"] != "success" or not row["raw_response"].strip():
            raise ValueError(f"Invalid response {key}")
        if row.get("run_name", result_name(cfg)) != result_name(cfg):
            raise ValueError(f"Mixed model or harness at {key}")
        answers[key] = row
    return answers, wanted


def summarize(folder, dataset, *, rules_only=False, hf_revision=None):
    cfg = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    trials, ids = cfg["trials"], cfg["question_ids"]
    answers, wanted = read_responses(folder, cfg)
    version = (dataset / "version.txt").read_text(encoding="utf-8").strip()
    if version != cfg["dataset_version"]:
        raise ValueError("Dataset version differs from the run")
    labels_path = dataset / "private/labels.jsonl"
    if not labels_path.is_file():
        raise ValueError(
            f"Scoring requires {labels_path}. Use a separate directory with reference labels."
        )
    labels = {}
    for label in read_jsonl(labels_path):
        if label["question_id"] in labels:
            raise ValueError("Duplicate label")
        labels[label["question_id"]] = label
    rubric_path = dataset / "private/rubric_version.txt"
    rubric_version = (
        rubric_path.read_text(encoding="utf-8").strip() if rubric_path.exists() else None
    )
    engine, rules = load_rules(dataset / "private", ids, rubric_version)
    inputs = json.loads((folder / "inputs.json").read_text(encoding="utf-8"))
    for qid in ids:
        if qid not in labels or qid not in inputs:
            raise ValueError(f"Missing label or run input for {qid}")
        if (
            "prompt" in labels[qid]
            and labels[qid]["prompt"].strip() != inputs[qid]["prompt"].strip()
        ):
            raise ValueError(f"Prompt changed for {qid}")
        if engine == "rules-3" and not all(
            isinstance(labels[qid].get(s), str) and labels[qid][s].strip()
            for s in ("answer", "prompt", "rubric")
        ):
            raise ValueError(f"Incomplete reference for {qid}")
    difficulty = {q: labels.get(q, {}).get("difficulty") for q in ids}
    reviews = (
        {} if rules_only else read_reviews(folder / "reviews.csv", rubric_version, result_name(cfg))
    )
    evidence = (
        annotations(folder, answers, result_name(cfg))
        if engine == "rules-3" and not rules_only
        else {}
    )
    storage = None
    if not set(reviews) <= answers.keys():
        raise ValueError("Unexpected review without a matching answer")
    rows, pending = [], []
    scores = {q: [] for q in ids}
    missing = []
    for key in wanted:
        qid, n = key
        if key not in answers:
            missing.append({"question_id": qid, "trial": n})
            continue
        text = answers[key]["raw_response"]
        rule = rules.get(qid, {})
        label = labels.get(qid, {})
        extraction = None
        if engine == "generic-v1":
            suggested, note = grade(text, label, rule)
            detail = ""
        elif rule.get("paths") or (rule.get("video") and rule["type"] == "route"):
            from .artifact_rules import evaluate, roots

            if storage is None:
                storage = roots(folder, dataset)
            result, extraction = evaluate(key, answers[key], inputs[qid], rule, storage)
            suggested, detail, note = result
        else:
            from .rulebased import score

            suggested, detail, note = score(text, label, rule, evidence.get(key))
        if suggested is not None and not 0 <= suggested <= 1:
            raise ValueError(f"Invalid calculated score for {key}")
        auto = None if note else suggested
        value, reviewer, review_detail = reviews.get(key, (auto, None, ""))
        # Human adjudication retains precedence. An older AI opinion is only
        # a cross-check when the new engine can grade the original answer.
        if reviewer == "ai_review" and auto is not None:
            if not math.isclose(auto, value, abs_tol=1e-10):
                note = f"Rule {auto:.6g} differs from previous review {value:.6g}"
                value = None
            else:
                value = auto
            reviewer, review_detail = None, ""
        if review_detail:
            detail = review_detail
        needs_review = bool(note) and reviewer is None
        estimate = suggested if needs_review else value
        if needs_review:
            files = (
                (extraction or {}).get("files")
                or evidence.get(key, {}).get("files")
                or answers[key].get("output_files", [])
            )
            if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
                files = []
            pending.append(
                {
                    "question_id": qid,
                    "trial": n,
                    "score": "",
                    "suggested": suggested,
                    "reason": note,
                    "detail": detail,
                    "answer": text,
                    "title": label.get("title"),
                    "files": " | ".join(files),
                    "reference": label.get("answer"),
                    "reference_states": json.dumps(rule["states"])
                    if rule.get("states") and not rule.get("video")
                    else "",
                    "rubric": label.get("rubric"),
                    "rubric_version": rubric_version,
                    "run_name": result_name(cfg),
                }
            )
        if estimate is not None:
            scores[qid].append(estimate)
        rows.append(
            {
                "run_name": result_name(cfg),
                "question_id": qid,
                "trial": n,
                "difficulty": difficulty[qid],
                "score": value,
                "auto_score": auto,
                "suggested": suggested if note else None,
                "is_correct": None if value is None else value == 1,
                "needs_review": needs_review,
                "detail": detail,
                "review_reason": note,
                "source": reviewer or ("pending" if needs_review else "rule"),
                "rule": rule.get("type", "manual"),
                "rubric_version": rubric_version,
            }
        )
        if extraction is not None:
            rows[-1]["extraction"] = extraction
        if rule.get("parser"):
            rows[-1]["parser"] = rule["parser"]
    write_jsonl(folder / "scores.jsonl", rows)
    save_csv(
        folder / "pending.csv",
        [
            "question_id",
            "trial",
            "score",
            "suggested",
            "title",
            "reason",
            "detail",
            "answer",
            "files",
            "reference",
            "reference_states",
            "rubric",
            "rubric_version",
            "run_name",
        ],
        pending,
    )
    report = {
        "model": result_name(cfg),
        "run_name": result_name(cfg),
        "api_model": cfg["model_name"],
        "harness": cfg["harness"],
        "trials": trials,
        "rubric_version": rubric_version,
        "expected": len(wanted),
        "answered": len(answers),
        "missing": missing,
        "pending": len(pending),
        "scored": sum(r["score"] is not None for r in rows),
        "automatic": sum(r["source"] == "rule" for r in rows),
        "reviewed": sum(r["source"] in ("human", "ai_review") for r in rows),
        "ai_reviewed": sum(r["source"] == "ai_review" for r in rows),
        "human_reviewed": sum(r["source"] == "human" for r in rows),
        "pending_questions": sorted({r["question_id"] for r in pending}),
        "unclassified": [q for q, d in difficulty.items() if d not in ("easy", "medium", "hard")],
        "resolved_models": sorted(
            {r["resolved_model"] for r in answers.values() if r.get("resolved_model")}
        ),
        "metrics": None,
        "provisional_metrics": None,
    }
    if hf_revision:
        report["hf_revision"] = hf_revision
    report["scoring_engine"] = engine
    report["rules_only"] = rules_only
    report["visual_automatic"] = sum(r["source"] == "rule" and "extraction" in r for r in rows)
    comparable = not report["unclassified"] and len(report["resolved_models"]) <= 1
    if sum(map(len, scores.values())) == len(wanted):
        key = "metrics" if not pending and comparable else "provisional_metrics"
        report[key] = metrics(scores, difficulty, trials)
    report["complete"] = report["metrics"] is not None
    report["status"] = (
        "complete"
        if report["complete"]
        else "provisional"
        if report["provisional_metrics"]
        else "incomplete"
    )
    write_json(folder / "summary.json", report)
    summary = {
        k: report[k]
        for k in (
            "model",
            "api_model",
            "harness",
            "rubric_version",
            "status",
            "answered",
            "expected",
            "automatic",
            "reviewed",
            "ai_reviewed",
            "human_reviewed",
            "pending",
        )
    }
    summary.update({k: report[k] for k in ("scoring_engine", "rules_only", "visual_automatic")})
    summary.update(report["metrics"] or report["provisional_metrics"] or {})
    save_csv(folder / "summary.csv", list(summary), [summary])
    print(" | ".join(f"{k}={v}" for k, v in summary.items()))
    return report
