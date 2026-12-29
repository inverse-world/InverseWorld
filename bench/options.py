"""Command-line options and API route selection. Never persist provider credentials."""

import argparse
import getpass
import math
import os
import re
import sys
from pathlib import Path

from .common import endpoint, load_env
from .profiles import (
    HARNESSES,
    MODELS,
    harness_choices,
    harness_key,
    model_key,
    result_name,
)

DEFAULT_DATA = Path("data/evaluation")
DEFAULT_CONCURRENCY = 3
MAX_CONCURRENCY = 64


def typed():
    """True when a person can answer a prompt. Windows also reports the NUL device as a terminal."""
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    if os.name == "nt":
        import ctypes
        import msvcrt

        mode = ctypes.c_uint()
        try:
            handle = msvcrt.get_osfhandle(sys.stdin.fileno())
        except OSError:
            return False
        return bool(
            ctypes.windll.kernel32.GetConsoleMode(ctypes.c_void_p(handle), ctypes.byref(mode))
        )
    return True


def ask_url(default):
    """Enter keeps the default. Anything else must be a valid API base URL."""
    while True:
        value = input(f"Base URL [Enter = {default}]: ").strip()
        if not value:
            return default
        try:
            return endpoint(value)
        except ValueError as exc:
            print(exc)


def ask_count(default=DEFAULT_CONCURRENCY):
    while True:
        value = input(f"Concurrent requests [Enter = {default}]: ").strip()
        if not value:
            return default
        if value.isdecimal() and 1 <= int(value) <= MAX_CONCURRENCY:
            return int(value)
        print(f"Enter a whole number from 1 to {MAX_CONCURRENCY}.")


def resolve_concurrency(parser, args, asking):
    if args.concurrency is None:
        args.concurrency = ask_count(DEFAULT_CONCURRENCY) if asking else DEFAULT_CONCURRENCY
    if not 1 <= args.concurrency <= MAX_CONCURRENCY:
        parser.error(f"--concurrency must be from 1 to {MAX_CONCURRENCY}")


def choose(items, title, default=None):
    keys = list(items)
    for n, key in enumerate(keys, 1):
        suffix = " [default]" if key == default else ""
        print(f"{n}. {items[key].label} ({key}){suffix}")
    while True:
        value = input(title).strip()
        if default and value.lower() in ("", "default", "native"):
            return default
        if value.isdecimal() and 1 <= int(value) <= len(keys):
            return keys[int(value) - 1]
        key = model_key(value) if items is MODELS else harness_key(value)
        if key in items:
            return key
        print("Select a number or name from the menu.")


def arguments(argv):
    p = argparse.ArgumentParser(
        description="Run independent multimodal API trials or grade saved responses.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument(
        "--data",
        type=Path,
        default=DEFAULT_DATA,
        help="Input directory, or a standalone local grading package with --score",
    )
    p.add_argument("--model", help="Chat Completions model ID or API-backed harness profile")
    p.add_argument("--harness", help="Use the model default (native) or Claude Code (cc)")
    p.add_argument(
        "--backend",
        choices=["gateway", "native"],
        help="Recognized profiles use native CLIs. Other IDs use Chat Completions.",
    )
    p.add_argument(
        "--docker", action="store_true", help="Use an existing Docker image instead of a local CLI"
    )
    p.add_argument(
        "--official",
        action="store_true",
        help="Use the vendor endpoint/key (always used for Gemini)",
    )
    p.add_argument("--model-id", help="Explicit model ID for a native CLI")
    p.add_argument("--base-url", help="Chat Completions API root, including any /v1 suffix")
    p.add_argument("--image", help="Custom native Docker image")
    p.add_argument("--ids", nargs="+", help="Restrict this run to these question IDs")
    p.add_argument("--trials", type=int, default=3, help="Total full-dataset rounds for this run")
    p.add_argument(
        "--concurrency",
        type=int,
        help=(
            "Simultaneous independent questions per round. "
            f"Prompted in the setup menu only (default {DEFAULT_CONCURRENCY})."
        ),
    )
    p.add_argument(
        "--one-round",
        action="store_true",
        help="Finish only the earliest unfinished round, keeping the planned total unchanged",
    )
    p.add_argument(
        "--out", type=Path, help="Output folder (same folder resumes an interrupted run)"
    )
    p.add_argument(
        "--effort",
        choices=["none", "low", "medium", "high", "xhigh", "max"],
        help="Gateway effort. Native runs always request the selected model's maximum",
    )
    p.add_argument(
        "--web", action="store_true", help="Gateway web_search_options, only if supported"
    )
    p.add_argument("--video", choices=["video_url", "frames", "frames-audio"], default="video_url")
    p.add_argument("--fps", type=float, default=1)
    p.add_argument(
        "--retries", type=int, default=2, help="Additional attempts on transient transport errors"
    )
    p.add_argument("--timeout", type=float, help="Optional HTTP timeout in seconds")
    p.add_argument(
        "--hf-revision", help="Hugging Face tag or commit for --download-only into an empty folder"
    )
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--download-only",
        action="store_true",
        help="Download InverseWorld inputs without starting a model",
    )
    group.add_argument(
        "--check", action="store_true", help="Offline input validation, no credentials required"
    )
    group.add_argument(
        "--list-models",
        action="store_true",
        help="Query the gateway for model IDs, no dataset sent",
    )
    group.add_argument(
        "--score", type=Path, metavar="RUN", help="Grade saved responses without calling a model"
    )
    group.add_argument("--profiles", action="store_true", help="Print native profiles offline")
    group.add_argument(
        "--install-only",
        action="store_true",
        help="Prepare one local CLI without credentials or questions",
    )
    group.add_argument(
        "--no-score",
        action="store_true",
        help="Stop after saving responses without downloading references",
    )
    p.add_argument(
        "--rules-only",
        action="store_true",
        help="With --score, ignore saved reviews and annotations",
    )
    args = p.parse_args(argv)
    if args.rules_only and not args.score:
        p.error("--rules-only requires --score")

    if args.hf_revision and not args.download_only:
        p.error("Use --hf-revision with --download-only, then run against the local copy.")
    if args.download_only:
        load_env()
        return args
    if args.score or args.profiles:
        return args
    if (
        args.trials < 1
        or args.retries < 0
        or not 0 < args.fps <= 120
        or (args.timeout is not None and (not math.isfinite(args.timeout) or args.timeout <= 0))
    ):
        p.error("Check --trials, --retries, --timeout and --fps")
    load_env()
    asking = typed() and not args.check and not args.install_only and not args.list_models
    interactive = False
    if args.list_models:
        if args.backend == "native":
            p.error("--list-models queries a Chat Completions endpoint")
        args.backend = "gateway"
    elif not args.model:
        if args.backend != "gateway":
            args.model = os.getenv("INVERSEWORLD_PROFILE") or None
        if not args.model and args.backend != "native":
            args.model = os.getenv("INVERSEWORLD_MODEL") or None
            if args.model:
                args.backend = "gateway"
        if not args.model and args.backend != "gateway" and asking:
            args.model = choose(MODELS, "Select model: ")
            interactive = True
        if not args.model and not args.check:
            p.error("Provide --model. Use --profiles to list available harness profiles.")

    selected = model_key(args.model)
    args.backend = args.backend or ("native" if selected else "gateway")
    if args.backend == "gateway":
        if (
            args.harness
            or args.docker
            or args.official
            or args.install_only
            or args.model_id
            or args.image
        ):
            p.error("Harness, vendor route and installation options require --backend native")
        route = args.base_url or os.getenv("INVERSEWORLD_BASE_URL")
        if not route and not args.check:
            p.error("Set INVERSEWORLD_BASE_URL or pass --base-url for the gateway")
        args.base_url = endpoint(route) if route else None
        resolve_concurrency(p, args, interactive)
        return args

    if not selected:
        p.error("Select --model from: " + ", ".join(MODELS))
    if args.web or args.video != "video_url" or args.timeout or args.fps != 1:
        p.error("--web, --video, --fps and --timeout are gateway options")
    if args.install_only and (args.docker or args.image):
        p.error("--install-only prepares a local CLI")
    args.model = selected
    provider = MODELS[selected]
    args.docker = bool(args.docker or args.image)
    if (args.official or selected == "gemini") and args.base_url:
        p.error("Vendor routes do not accept --base-url")
    if args.effort and args.effort != provider.max_effort:
        p.error(
            f"{provider.label} uses {provider.max_effort}. Omit --effort to set it automatically."
        )
    args.effort = provider.max_effort
    choices = harness_choices(selected)
    default = provider.default_harness
    requested = (args.harness or os.getenv("INVERSEWORLD_HARNESS") or "").strip().lower()
    if not requested and interactive and len(choices) > 1:
        args.harness = choose(
            choices, f"Select harness [Enter = {HARNESSES[default].label}]: ", default
        )
    elif requested in ("", "default", "native", "auto"):
        args.harness = default
    else:
        args.harness = harness_key(requested)
        if args.harness not in choices:
            p.error(
                f"{provider.label} supports only " + " or ".join(h.label for h in choices.values())
            )
    forced_official = args.official or selected == "gemini"
    route = args.base_url or os.getenv("INVERSEWORLD_BASE_URL")
    if interactive and not forced_official and not args.base_url:
        # Validate before displaying a configured URL. Enter preserves its key source.
        default_url = endpoint(route) if route else provider.official_base
        chosen = ask_url(default_url)
        if chosen != default_url:
            route = None if chosen == provider.official_base else chosen
    args.official = forced_official or not route
    args.base_url = None if args.official else endpoint(route)
    if not args.official and not args.model_id:
        args.model_id = os.getenv(f"INVERSEWORLD_{selected.upper()}_MODEL") or None
    if args.model_id:
        other = model_key(args.model_id)
        if other and other != selected:
            p.error(f"Use --model {other} to request that model's reasoning settings")
        if args.model_id.casefold() in (selected, provider.label.casefold()):
            args.model_id = None
    resolve_concurrency(p, args, interactive)
    return args


def configure(args):
    cfg = {
        "backend": args.backend,
        "sampling_params": {},
        "trials": args.trials,
        "language": "en",
        "reasoning_effort": args.effort or "provider-default",
        "tools_enabled": [],
        "media_processing": "original files",
        "input_policy": "English prompt and ordered task media",
        "runner_version": "1.0",
    }
    if args.backend == "gateway":
        from importlib.metadata import PackageNotFoundError, version

        try:
            sdk_version = version("openai")
        except PackageNotFoundError:
            sdk_version = "unavailable"
        name = args.model or "offline"
        base = args.base_url or "offline"
        cfg.update(
            model_name=name,
            model_version=name,
            platform=base,
            harness="OpenAI-compatible Chat Completions",
            harness_version=sdk_version,
            tools_enabled=["web_search_options requested"] if args.web else [],
            media_processing={
                "video": args.video,
                "fps": args.fps if args.video != "video_url" else None,
                "archive": "expand images and audio in ZIP order",
                "audio": "wav/mp3 or convert PCM",
            },
        )
    elif args.backend == "native":
        provider = MODELS[args.model]
        harness = HARNESSES[args.harness]
        name = (provider.official_id if args.official else "") or provider.api_id
        model = args.model_id or name
        image = (args.image or f"eval-{harness.docker_stage}:local") if args.docker else None
        if image and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_./:@-]*", image):
            raise ValueError("Invalid Docker image name")
        direct = args.model == "gemini" and args.harness == "antigravity"
        base = "Gemini API" if direct else (args.base_url or provider.official_base)
        label = provider.label if model == provider.api_id else model
        cfg.update(
            model_name=model,
            model_version=model,
            platform=base,
            profile=args.model,
            display_name=label,
            harness_id=args.harness,
            harness=harness.label,
            image=image,
            runtime="docker" if args.docker else "local",
            reasoning_effort=provider.max_effort,
            tools_enabled=["native tools; web search unverified"],
            native_adapter_version="2.0" if direct else "2.1",
            custom_route=not args.official,
        )
        if args.harness == "claude":
            cfg["protocol"] = "Claude Code Messages to Chat Completions"
        elif args.harness == "antigravity":
            cfg["protocol"] = "Gemini API"
        if args.harness != "antigravity":
            cfg["tool_policy"] = "headless-restricted"
            if args.docker:
                cfg["tool_policy"] = "docker-workspace"
            elif sys.platform == "darwin":
                cfg["media_sandbox"] = "macos-local-python-ffmpeg"
                cfg["tool_policy"] = "macos-workspace"
    if not cfg["model_name"].strip() or cfg["model_name"].startswith("-"):
        raise ValueError("Invalid model")
    cfg["run_name"] = result_name(cfg)
    return cfg


def secret(args):
    var = "INVERSEWORLD_API_KEY"
    if args.backend == "native" and not args.base_url:
        var = MODELS[args.model].official_key
    key = os.getenv(var, "").strip()
    if not key and sys.stdin.isatty():
        key = getpass.getpass(f"{var} (hidden): ").strip()
    if not key:
        raise ValueError("Missing " + var + ". Set it in .env or your environment.")
    if any(c.isspace() for c in key):
        raise ValueError(f"Invalid whitespace in {var}")
    return key
