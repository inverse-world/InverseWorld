"""Allow media commands for MiniMax and Claude Code inside a restricted macOS job."""

import json
import os
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit


def prepare(home, cwd, command, spec, env):
    if sys.platform != "darwin" or not command or not Path("/usr/bin/sandbox-exec").is_file():
        raise ValueError("Sandboxed media requires macOS sandbox-exec and the local CLI")
    url = urlsplit(spec["base"])
    if url.hostname != "127.0.0.1" or not url.port:
        raise ValueError("Expected a loopback relay for media")
    claude = spec["name"] == "claude"
    if claude:
        node = Path(command[0]).resolve()
        if len(command) != 1 or node.name != "claude":
            raise ValueError("Expected the native Claude Code binary")
        modules = node.parent
    else:
        node, entry = [Path(c).resolve() for c in command]
        if entry.name != "cli.js" or not str(entry).endswith(
            "/node_modules/@minimax-ai/code/cli.js"
        ):
            raise ValueError(
                "Use the project-managed MiniMax Code installation for sandboxed audio"
            )
        modules = entry.parents[2]
    home, cwd = home.resolve(), cwd.resolve()
    # Keep the allow-list in this run's private profile only. The whole process tree
    # is OS-confined before the CLI can read it. No implicit fallback to a bare shell.
    media = shutil.which("ffmpeg", path=env["PATH"]) if "media_bin" in spec else None
    if "media_bin" in spec and not media:
        raise ValueError("Missing FFmpeg")
    programs = ["python3", "file"]
    paths = [str(node.parent), "/usr/bin", "/bin"]
    if claude:
        # Keep aliases in the disposable profile, never on the host PATH.
        aliases = home / "bin"
        aliases.mkdir(exist_ok=True)
        # Apple's python3 launcher looks at argv[0], so a symlink named python fails.
        wrapper = aliases / "python"
        wrapper.write_text('#!/bin/sh\nexec /usr/bin/python3 "$@"\n', encoding="utf-8")
        wrapper.chmod(0o700)
        paths.insert(0, str(aliases))
        if spec.get("image_libs"):
            env["PYTHONPATH"] = spec["image_libs"]
    if media:
        programs.append("ffmpeg")
        paths.insert(1, str(Path(media).parent))
    allow = [
        {"tool_name": "bash", "matcher": {"kind": "command", "pattern": name + ":*"}}
        for name in programs
    ]
    rules = {"version": 2, "allow": allow, "deny": [], "ask": []}
    if not claude:
        (home / ".mcode/permission.json").write_text(json.dumps(rules), encoding="utf-8")
    env.update(
        PATH=os.pathsep.join(paths),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONNOUSERSITE="1",
        SHELL="/bin/bash",
    )
    params = {
        "NODE": node,
        "MODULES": modules,
        "HOME": home,
        "WORK": cwd,
        "IMAGELIBS": env.get("PYTHONPATH") or modules,
        "FFMPEG": Path(media).resolve() if media else "/dev/null",
    }
    policy = r"""
(version 1)
(deny default)
(allow process-fork process-exec)
(allow signal (target self))
(allow sysctl-read)
(allow mach-lookup (global-name "com.apple.system.logger")
                   (global-name "com.apple.cfprefsd.daemon")
                   (global-name "com.apple.system.notification_center")
                   (global-name "com.apple.system.opendirectoryd.libinfo"))
(allow file-read-metadata)
(allow file-read*
    (literal "/") (subpath "/System") (subpath "/usr") (subpath "/bin")
    (subpath "/sbin") (subpath "/Library/Developer/CommandLineTools")
    (subpath "/private/var/db/timezone") (literal "/private/etc/localtime")
    (literal "/dev/urandom") (literal "/dev/random") (literal "/dev/null")
    (literal "/dev/zero") (subpath "/dev/fd")
    (literal (param "NODE")) (literal (param "FFMPEG")) (subpath (param "MODULES"))
    (subpath (param "IMAGELIBS")))
(allow file-read* file-write* (subpath (param "HOME")) (subpath (param "WORK")) (literal "/dev/null"))
(allow network-outbound (remote tcp "localhost:PORT"))
""".replace("localhost:PORT", f"localhost:{url.port}")
    args = ["/usr/bin/sandbox-exec"]
    for k, v in params.items():
        args.extend(["-D", f"{k}={v}"])
    return args + ["-p", policy, *command]
