"""Combine complete reports from the same dataset, selection, inputs and trial count."""

import argparse
import json
from pathlib import Path

from bench.profiles import result_name
from bench.score import save_csv


def collect(folders, output):
    rows = []
    common = None
    for folder in folders:
        cfg = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        result = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        if (
            not result.get("complete")
            or result.get("api_model", result.get("model")) != cfg["model_name"]
        ):
            raise ValueError(f"{folder}: missing answers or outstanding reviews, rerun --score")
        sources = ["responses.jsonl", "config.json", "inputs.json", "manifest.json"]
        if not result.get("rules_only"):
            sources.extend(("reviews.csv", "annotations.jsonl"))
        if any(
            path.exists() and path.stat().st_mtime_ns > (folder / "summary.json").stat().st_mtime_ns
            for path in (folder / s for s in sources)
        ):
            raise ValueError(f"{folder}: inputs changed; rerun --score")
        inputs = json.loads((folder / "inputs.json").read_text(encoding="utf-8"))
        question_set = {
            key: (val["prompt"], [p[:2] for p in val["media"]]) for key, val in inputs.items()
        }
        key = (
            cfg["dataset_version"],
            cfg["trials"],
            result.get("rubric_version"),
            result.get("scoring_engine"),
            result.get("hf_revision"),
            result.get("rules_only", False),
            question_set,
        )
        if common is not None and key != common:
            raise ValueError(
                f"{folder}: different dataset, Hub revision, scorer, review mode, rubric version, inputs or trial count"
            )
        common = key
        if (
            result.get("run_name", result_name(cfg)) != result_name(cfg)
            or result.get("harness") != cfg["harness"]
        ):
            raise ValueError(f"{folder}: model or harness differs, rerun --score")
        rows.append(
            {
                "Model + Harness": result_name(cfg),
                "Scorer": result.get("scoring_engine", ""),
                "Hub revision": result.get("hf_revision", ""),
                "Rules only": result.get("rules_only", False),
                "Rubric": result.get("rubric_version"),
                "Model": cfg.get("display_name", cfg["model_name"]),
                "API model": cfg["model_name"],
                "Harness": cfg["harness"],
                "Backend": cfg["backend"],
                "Runtime": cfg.get("runtime", ""),
                "CLI version": cfg["harness_version"],
                "Route": cfg["platform"],
                "Resolved model": ", ".join(result["resolved_models"]),
                "Effort requested": cfg["reasoning_effort"],
                "Media": json.dumps(cfg["media_processing"], ensure_ascii=False)
                if isinstance(cfg["media_processing"], dict)
                else cfg["media_processing"],
                **result["metrics"],
            }
        )
    save_csv(output, list(rows[0]), rows)
    print(f"Saved {len(rows)} reports to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, default=Path("runs/main.csv"))
    args = parser.parse_args()
    try:
        collect(args.folders, args.out)
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(str(exc))
