"""Run independent English multimodal trials or grade saved responses."""

import datetime
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

from bench.common import (
    CallError,
    input_manifest,
    read_jsonl,
    read_questions,
    video_task,
    write_json,
    write_jsonl,
)
from bench.dataset import download, grading_revision
from bench.gateway import Gateway
from bench.hub_scoring import score_from_hub
from bench.install import resolve
from bench.media import prepare
from bench.native import Native, image_task, inspect_image
from bench.options import DEFAULT_DATA, arguments, configure, secret
from bench.profiles import HARNESSES, MODELS, result_name
from bench.score import summarize
from bench.tools import summarize as summarize_tools

_ERROR_LOCK = Lock()


@contextmanager
def locked(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".run.lock").open("a+") as f:
        if os.name == "posix":
            import fcntl

            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Another process is using this run") from None
        else:
            import msvcrt

            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        yield


def init_run(folder, cfg, manifest):
    config = folder / "config.json"
    inputs = folder / "inputs.json"
    records = folder / "responses.jsonl"
    if config.exists():
        old = json.loads(config.read_text(encoding="utf-8"))
        changed = [k for k, value in cfg.items() if old.get(k) != value]
        if changed or json.loads(inputs.read_text(encoding="utf-8")) != manifest:
            raise ValueError(
                "Settings or inputs changed. Choose a new --out. " + ", ".join(changed)
            )
        cfg.update(old)
    else:
        if any(p.name != ".run.lock" for p in folder.iterdir()):
            raise ValueError("Use an empty output directory or a valid existing run")
        cfg.update(
            evaluation_date=datetime.datetime.now().astimezone().isoformat(), resolved_model=None
        )
        write_json(inputs, manifest)
        write_jsonl(records, [])
        write_json(config, cfg)
    responses = {}
    for item in read_jsonl(records):
        slot = item["question_id"], item["trial"]
        if (
            slot in responses
            or slot[0] not in manifest
            or type(slot[1]) is not int
            or not 1 <= slot[1] <= cfg["trials"]
            or item["status"] != "success"
            or not item["raw_response"].strip()
        ):
            raise ValueError(f"Invalid existing answer {slot}")
        if item.get("run_name", cfg["run_name"]) != cfg["run_name"]:
            raise ValueError(f"Model and harness differ for {slot}")
        responses[slot] = item
    return responses


def request(fn, folder, slot, retries, run_name):
    for i in range(retries + 1):
        start = time.monotonic()
        try:
            result = fn()
            if result is not None:
                result["latency"] = round(time.monotonic() - start, 3)
            return result
        except CallError as exc:
            with _ERROR_LOCK, (folder / "errors.jsonl").open("a", encoding="utf-8") as log:
                event = {
                    "run_name": run_name,
                    "question_id": slot[0],
                    "trial": slot[1],
                    "attempt": i + 1,
                    "time": datetime.datetime.now().astimezone().isoformat(),
                    "error": str(exc),
                }
                print(json.dumps(event), file=log)
            print(f"{slot[0]} trial {slot[1]}: {exc}", file=sys.stderr)
            if exc.fatal:
                raise
            if not exc.retryable or i == retries:
                return None
            time.sleep(min(2**i, 30))


def check(args, cfg, qs):
    print(
        cfg["run_name"],
        "|",
        cfg["model_name"],
        cfg["reasoning_effort"],
        cfg["platform"],
        "| offline, no API requests",
    )
    for qid, q in qs.items():
        if args.backend == "gateway":
            parts, overrides = prepare(args.data, q, args.video, args.fps)
            types = [part["type"] for part in parts]
            print(
                qid,
                ", ".join(f"{kind} x {types.count(kind)}" for kind in dict.fromkeys(types)),
                " | ".join(overrides or []),
            )
        else:
            print(qid, " ".join(Path(p).suffix for p in q["media"]))
    schedule = "next unfinished round only" if args.one_round else "one complete round at a time"
    print(
        f"{len(qs)} questions x {args.trials} rounds ({schedule}, concurrency {args.concurrency}). Endpoint and CLI support not checked."
    )
    print("Results:", args.out or output_folder(cfg))


def prepare_native(args, cfg):
    if args.docker:
        return None, inspect_image(args.harness, cfg["image"])
    return resolve(args.harness)


def scheduled_rounds(missing, responses, trials, one_round):
    """Check each round against the live saved answers before advancing."""
    for n, qids in missing.items():
        if not qids:
            continue
        print(f"Round {n}/{trials} | {len(qids)} questions remaining", flush=True)
        yield n, qids
        unanswered = [qid for qid in qids if (qid, n) not in responses]
        if unanswered:
            print(
                f"Round {n}/{trials} incomplete | missing: {', '.join(unanswered)}. "
                "Rerun the same command to resume.",
                flush=True,
            )
            return
        print(f"Round {n}/{trials} complete.", flush=True)
        if one_round:
            return


def run_round(qids, limit, ask, save):
    """Bound in-flight work. Only the scheduler writes responses and run metadata."""
    if limit == 1 or len(qids) == 1:
        for qid in qids:
            save(qid, *ask(qid))
        return

    queue = iter(qids)
    failure = None
    active = {}
    with ThreadPoolExecutor(max_workers=limit, thread_name_prefix="question") as pool:
        while True:
            if failure is None:
                while len(active) < limit:
                    qid = next(queue, None)
                    if qid is None:
                        break
                    active[pool.submit(ask, qid)] = qid
            if not active:
                break
            try:
                done, _ = wait(active, return_when=FIRST_COMPLETED)
            except KeyboardInterrupt as exc:
                if failure is not None:
                    raise
                print("Stopping new work. Saving in-flight results ...", file=sys.stderr)
                failure = exc
                continue
            for job in done:
                qid = active.pop(job)
                try:
                    result = job.result()
                except Exception as exc:  # noqa: BLE001 — re-raised after saving other jobs
                    # Drain other paid requests, without scheduling additional work.
                    failure = failure or exc
                    continue
                try:
                    save(qid, *result)
                except CallError as exc:
                    failure = failure or exc
    if failure is not None:
        raise failure


def run_batch(args, cfg, qs, folder):
    manifest = input_manifest(args.data, qs)
    command = None
    new_run = not (folder / "config.json").exists()
    if args.backend == "native" and new_run:
        command, cfg["harness_version"] = prepare_native(args, cfg)
    responses = init_run(folder, cfg, manifest)
    revision = grading_revision(args.data, cfg)
    if revision and not cfg.get("hf_revision"):
        cfg["hf_revision"] = revision
        write_json(folder / "config.json", cfg)
    # A resumed run may use a lower limit without invalidating the original answers.
    cfg["concurrency"] = args.concurrency
    client = None
    missing = {
        n: [qid for qid in qs if (qid, n) not in responses] for n in range(1, args.trials + 1)
    }
    remaining = sum(map(len, missing.values()))
    first_round = next((n for n, qids in missing.items() if qids), None)
    print(
        f"{folder} | {remaining} remaining | concurrency {args.concurrency} | {cfg['run_name']} | {cfg['reasoning_effort']} | {cfg['platform']}",
        flush=True,
    )
    if remaining and args.backend == "gateway":
        # Validate all selected formats before sending any of this run to the gateway.
        for qid in dict.fromkeys(q for qids in missing.values() for q in qids):
            prepare(args.data, qs[qid], args.video, args.fps)
        client = Gateway(
            secret(args), cfg["platform"], cfg["model_name"], args.effort, args.web, args.timeout
        )
    elif remaining and args.backend == "native":
        if not new_run:
            command, current_version = prepare_native(args, cfg)
            if current_version != cfg["harness_version"]:
                raise ValueError(
                    "CLI version changed. Choose a new --out to avoid mixing versions."
                )
        client = Native(
            args.harness,
            secret(args),
            cfg["image"],
            cfg["model_name"],
            cfg["reasoning_effort"],
            None if cfg["platform"] == "Gemini API" else cfg["platform"],
            command=command,
            profile=args.model,
        )
    order = [(qid, trial) for trial in missing for qid in qs]

    def ask(qid, n):
        q = qs[qid]
        overrides = None
        if args.backend == "gateway":
            parts, overrides = prepare(args.data, q, args.video, args.fps)
            record = request(
                lambda: client.ask(parts), folder, (qid, n), args.retries, cfg["run_name"]
            )
        else:
            options = {}
            if image_task(q) and not args.docker:
                options["image_dir"] = folder / "outputs" / qid / str(n)
                overrides = ["Requested PNG delivery via outputs/001.png and outputs/002.png"]
            elif video_task(q) and not args.docker:
                options["video_dir"] = folder / "outputs" / qid / str(n)
            record = request(
                lambda: client.ask(args.data, q, **options),
                folder,
                (qid, n),
                args.retries,
                cfg["run_name"],
            )
        return record, overrides

    def save(qid, n, record, overrides):
        if record is None:
            return
        row = {
            "question_id": qid,
            "trial": n,
            "status": "success",
            "error_message": None,
            "concurrency": args.concurrency,
            "input_overrides": overrides,
            "run_name": cfg["run_name"],
            "model": cfg["model_name"],
            "harness": cfg["harness"],
            "reasoning_effort": cfg["reasoning_effort"],
            **record,
        }
        for warning in (row.get("gateway") or {}).get("tool_warnings", []):
            print(f"{qid} [{n}/{args.trials}] tool warning: {warning}", file=sys.stderr)
        for warning in row.get("output_warnings", []):
            print(f"{qid} [{n}/{args.trials}] output warning: {warning}", file=sys.stderr)
        if cfg.get("harness_id") == "antigravity" and row.get("permission_denials"):
            print(
                f"{qid} [{n}/{args.trials}] Antigravity denied {row['permission_denials']} action(s).",
                file=sys.stderr,
            )
        responses[qid, n] = row
        write_jsonl(folder / "responses.jsonl", (responses[k] for k in order if k in responses))
        if cfg.get("tool_policy"):
            write_json(folder / "tool_summary.json", summarize_tools(responses.values()))
        models = sorted(
            {r["resolved_model"] for r in responses.values() if r.get("resolved_model")}
        )
        cfg["resolved_model"] = models[0] if len(models) == 1 else models or None
        write_json(folder / "config.json", cfg)
        print(f"{qid} [{n}/{args.trials}] saved", flush=True)
        if len(models) > 1:
            raise CallError(
                "Backend returned different model IDs. Stopping to prevent further mixing.",
                fatal=True,
            )

    try:
        for n, qids in scheduled_rounds(missing, responses, args.trials, args.one_round):
            run_round(
                qids,
                args.concurrency,
                lambda qid, trial=n: ask(qid, trial),
                lambda qid, record, overrides, trial=n: save(qid, trial, record, overrides),
            )
    finally:
        if isinstance(client, Gateway):
            client.close()
        absent = [
            {"question_id": q, "trial": n}
            for n, qids in missing.items()
            for q in qids
            if (q, n) not in responses
        ]
        # Save the complete raw run before any network or grading failure.
        if remaining or not (folder / "summary.json").exists():
            report = {
                "run_name": cfg["run_name"],
                "model": cfg["run_name"],
                "api_model": cfg["model_name"],
                "harness": cfg["harness"],
                "reasoning_effort": cfg["reasoning_effort"],
                "status": "missing" if absent else "ready_for_scoring",
                "answered": len(responses),
                "expected": len(qs) * args.trials,
                "missing": absent,
                "metrics": None,
                "complete": False,
                "output_warnings": [
                    {"question_id": q, "trial": n, "warnings": r["output_warnings"]}
                    for (q, n), r in responses.items()
                    if r.get("output_warnings")
                ],
            }
            write_json(folder / "summary.json", report)
        print(f"{len(responses)}/{len(qs) * args.trials} saved.")

    if absent:
        if args.one_round and first_round and all((q, first_round) in responses for q in qs):
            print("Paused after one complete round. Rerun the same command for the next round.")
            return 0
        return 2

    print(f"Results saved locally in {folder}.")
    if args.no_score:
        return 0
    if (args.data / "private/labels.jsonl").is_file():
        report = summarize(folder, args.data)
    elif revision:
        if not remaining:
            previous = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
            if previous.get("scoring_engine") and previous.get("hf_revision") == revision:
                print("Already graded. Use --score to recompute scores.")
                return 0 if previous["complete"] else 2
        print("All planned responses are saved. Starting automatic scoring.", flush=True)
        try:
            report = score_from_hub(folder, args.data, rules_only=True)
        except (OSError, ValueError, KeyError) as exc:
            raise ValueError(
                f"Answers saved. Grading failed: {exc}. Retry with "
                f'python run.py --score "{folder}" --data "{args.data}" --rules-only'
            ) from None
    else:
        return 0
    if report["pending"]:
        print(f"{report['pending']} responses need review. See {folder / 'pending.csv'}.")
    return 0 if report["complete"] else 2


def output_folder(cfg):
    pair = result_name(cfg).replace(" + ", "+")
    slug = re.sub(r"[^a-zA-Z0-9_+.-]+", "-", pair).strip("-")
    return Path("runs") / f"{cfg['backend']}-{slug}"


def main(argv=None):
    args = arguments(argv)
    if args.download_only:
        download(args.data, args.hf_revision)
        return 0
    if args.profiles:
        print("Model / API ID / default harness / maximum requested effort")
        for name, m in MODELS.items():
            print(
                f"{name:10} {m.label:27} {m.api_id:27} {HARNESSES[m.default_harness].label:18} {m.max_effort}"
            )
        print("Harness: native (default) or cc (Claude Code). Hy4 already defaults to Claude Code.")
        return 0
    if args.score:
        if not (args.score / "config.json").is_file():
            raise ValueError("No such run folder")
        with locked(args.score):
            if (args.data / "private/labels.jsonl").is_file():
                report = summarize(args.score, args.data, rules_only=args.rules_only)
            else:
                report = score_from_hub(args.score, args.data, rules_only=args.rules_only)
        return 0 if report["complete"] else 2
    cfg = configure(args)
    if args.backend == "native" and not args.check:
        print(f"{cfg['run_name']} | {cfg['reasoning_effort']} | {cfg['platform']}", flush=True)
    if args.install_only:
        _, version = resolve(args.harness)
        print(f"{cfg['harness']} ready: {version}")
        return 0
    if args.list_models:
        client = Gateway(secret(args), cfg["platform"], cfg["model_name"])
        try:
            print("\n".join(client.models()))
        finally:
            client.close()
        return 0
    if not (args.data / "questions.jsonl").is_file():
        if args.check or args.data != DEFAULT_DATA:
            raise ValueError(
                f"No questions.jsonl under {args.data}. Run 'python run.py --download-only' "
                "first, or pass --data with a local input directory."
            )
        download(args.data)
    qs = read_questions(args.data, args.ids)
    cfg["question_ids"] = list(qs)
    cfg["dataset_version"] = (args.data / "version.txt").read_text(encoding="utf-8").strip()
    if not cfg["dataset_version"]:
        raise ValueError("Empty dataset version")
    if args.check:
        check(args, cfg, qs)
        return 0
    folder = args.out or output_folder(cfg)
    with locked(folder):
        return run_batch(args, cfg, qs, folder)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except (OSError, ValueError, CallError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit(f"Error: {exc}")
    except subprocess.SubprocessError as exc:
        raise SystemExit(
            f"CLI setup failed ({type(exc).__name__}). Check installation output and try --install-only."
        )
    except EOFError:
        sys.exit("No input received. Use --model and set the corresponding API key.")
    except KeyboardInterrupt:
        sys.exit("Interrupted. Rerun the same command to resume.")
