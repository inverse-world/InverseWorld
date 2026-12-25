"""Resolve submitted media for private offline scoring. Paths in model text are never opened."""

import json
import math
import operator
import re
from pathlib import Path

from .rulebased import Result, route


def roots(folder, dataset):
    # Bind the organizer's read-only external folders explicitly, never from a submission.
    settings = dataset / "private/media.local.json"
    local = json.loads(settings.read_text(encoding="utf-8")) if settings.is_file() else {}
    media = Path(local.get("evaluation", dataset.parent / "evaluation")).resolve()
    base = folder.resolve()
    outputs = Path(local.get("outputs", {}).get(str(base), base)).resolve()
    entries = {}
    manifest = folder / "manifest.json"
    if manifest.is_file():
        for row in json.loads(manifest.read_text(encoding="utf-8")).get("attachments", []):
            entries.setdefault((row["question_id"], row["trial"]), []).append(row)
    return media, outputs, entries


def regular(root, relative):
    p = root / relative
    if (
        not p.is_relative_to(root)
        or p.resolve() != p
        or not p.is_file()
        or not 24 <= p.stat().st_size <= 256 * 1024 * 1024
    ):
        raise ValueError("Missing or unsafe attachment: " + relative)
    return p


def evaluate(key, response, inputs, rule, storage):
    info = {}
    try:
        import cv2
    except ImportError:
        return Result(None, "Install requirements-scoring.txt", rule["reason"]), info
    try:
        media, outputs, entries = storage
        q, n = key
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", q):
            raise ValueError("Invalid attachment ID")
        saved = entries.get(key, [])
        listed = response.get("output_files", [])
        indexed = [r["path"] for r in saved]
        if not isinstance(listed, list) or not all(isinstance(f, str) for f in listed + indexed):
            raise ValueError("Invalid attachment list")
        if indexed and listed and indexed != listed:
            raise ValueError("Attachment manifest differs from response")
        files = listed or indexed
        if not files or response.get("output_warnings"):
            raise ValueError("Missing or incomplete export")
        info["files"] = files
        info["restored"] = any(r.get("source") == "rendered_from_original_commands" for r in saved)
        video = rule.get("video", False)
        if len(files) > (1 if video else 2):
            return Result(0, "Too many submitted media files."), info
        prefix = rf"(?:outputs/{re.escape(q)}/{n}/|supplemental/{re.escape(q)}/{n}/outputs/)"
        ext = r"[^/\\:]+\.mp4" if video else r"00[12]\.png"
        if len(set(files)) != len(files) or any(
            not re.fullmatch(prefix + ext, f, re.IGNORECASE) for f in files
        ):
            raise ValueError("Unexpected or repeated output path")
        paths = [regular(outputs, f) for f in files]
        if video:
            with paths[0].open("rb") as stream:
                if stream.read(12)[4:8] != b"ftyp":
                    raise ValueError("Unsupported MP4 container")
            from .hud import extract_run

            info.update(extract_run(paths[0], rule))
            if abs(info["duration"] - rule["duration"]) > rule["slack"] + 1e-8:
                return Result(0, "Video duration outside tolerance."), info
            if len(info["states"]) != len(rule["states"]):
                raise ValueError("State sequence length mismatch")
            acc = route(rule["states"], info["states"])
            msg = "HUD extraction, adjusted seconds: " + str(
                [x["second"] for x in info["transitions"]]
            )
            if info["restored"]:
                msg += ". Rendered again using original commands."
            return Result(acc, msg), info
        from .visual_rules import extract_ball

        rels = [rec[0] for rec in inputs["media"] if rec[0].lower().endswith(".mp4")]
        if (
            len(rels) != 2
            or len(paths) != 2
            or any(not re.fullmatch(rf"media/{re.escape(q)}/[\w.-]+\.mp4", r) for r in rels)
        ):
            raise ValueError("Need both images and the two original clips")
        balls = info["balls"] = []
        points = 0
        for i, (path, rel) in enumerate(zip(paths, rels)):
            ball = extract_ball(path, regular(media, rel), rule["origins"][i])
            features = ball.pop("features")
            tests = rule["trajectories"][rule["paths"][i]]
            comparisons = {"<": operator.lt, ">": operator.gt, "<=": operator.le, ">=": operator.ge}
            ball["trajectory_ok"] = all(
                comparisons[op](features[k], threshold) for k, op, threshold in tests
            )
            ball["arrow_ok"] = ball.pop("arrow_sign") == rule["arrow_sign"]
            distance = math.dist(ball["center"], rule["targets"][i])
            if abs(distance - rule["radius"]) <= rule["boundary"]:
                raise ValueError("Circle near the grading boundary")
            ball.update(error_px=round(distance, 3), landing_ok=distance <= rule["radius"])
            points += sum(
                w * ball[k]
                for w, k in zip(rule["weights"], ("trajectory_ok", "arrow_ok", "landing_ok"))
            )
            balls.append(ball)
        return Result(
            points / (len(balls) * sum(rule["weights"])),
            " / ".join(
                f"走势 {int(b['trajectory_ok'])}，箭头 {int(b['arrow_ok'])}，偏差 {b['error_px']:.1f} px"
                for b in balls
            ),
        ), info
    except ImportError as exc:
        why = "Missing local extraction dependencies: " + str(exc)
    except (OSError, ValueError, ArithmeticError, IndexError, cv2.error) as exc:
        why = str(exc)
    return Result(None, why, rule["reason"]), info
