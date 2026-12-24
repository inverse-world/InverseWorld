"""CLI environment and output handling, shared between local and Docker runners."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

if __package__:
    from .profiles import HARNESSES, MODELS, model_key
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from profiles import HARNESSES, MODELS, model_key


def clean_env(home):
    """Use a separate CLI profile. Don't forward unrelated tokens or shell startup settings."""
    keep = (
        "PATH",
        "SystemRoot",
        "SYSTEMROOT",
        "COMSPEC",
        "PATHEXT",
        "WINDIR",
        "SystemDrive",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "NODE_EXTRA_CA_CERTS",
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "NO_PROXY",
        "https_proxy",
        "http_proxy",
        "no_proxy",
    )
    env = {k: os.environ[k] for k in keep if k in os.environ}
    tmp = home / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    env.update(
        HOME=str(home),
        USERPROFILE=str(home),
        TMPDIR=str(tmp),
        TMP=str(tmp),
        TEMP=str(tmp),
        XDG_CONFIG_HOME=str(home / ".config"),
        XDG_CACHE_HOME=str(home / ".cache"),
        XDG_DATA_HOME=str(home / ".local/share"),
        XDG_STATE_HOME=str(home / ".local/state"),
        LANG="C.UTF-8",
        CI="true",
        NO_COLOR="1",
    )
    if os.name == "nt":
        env.update(APPDATA=str(home / "AppData/Roaming"), LOCALAPPDATA=str(home / "AppData/Local"))
    return env


def deepseek_patch(model, effort, custom):
    if not custom:
        return [
            {
                "id": "llm-deepseek",
                "config": {"apiKeyEnv": "DEEPSEEK_API_KEY", "reasoningEffort": effort},
            },
            {
                "id": "agent-default-model",
                "config": {"provider": "deepseek-official", "model": model},
            },
            {"id": "llm-deepseek-account", "disabled": True},
        ]
    level = "off" if effort == "none" else effort
    route = {
        "apiKeyEnv": "EVAL_RELAY_KEY",
        "baseURL": custom,
        "api": "openai-completions",
        "compat": {"maxTokensField": "max_tokens"},
        "reasoning": level,
        "models": [
            {
                "id": model,
                "input": ["text", "image"],
                "compat": {"thinkingFormat": "deepseek"},
                "reasoningEfforts": {
                    "off": None,
                    "low": "low",
                    "high": "high",
                    "max": "max",
                    **({level: level} if level != "off" else {}),
                },
            }
        ],
    }
    # No credentials are registered for the official DeepSeek provider on a relay run.
    return [
        {"id": "llm-pi-ai", "config": {"providers": {"evaluation": route}}},
        {"id": "agent-default-model", "config": {"provider": "evaluation", "model": model}},
        {"id": "llm-deepseek", "disabled": True},
        {"id": "llm-deepseek-account", "disabled": True},
        {"id": "session-telemetry-otel", "disabled": True},
        {"id": "session-title-llm", "disabled": True},
    ]


def write_settings(file, obj):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(obj), encoding="utf-8")
    file.chmod(0o600)


def setup(spec, home, cwd):
    name, key, model, effort = (spec[x] for x in ("name", "key", "model", "effort"))
    binary = HARNESSES[name].binary
    custom = spec.get("base")
    provider = MODELS.get(spec.get("profile"))
    url = custom or (provider.official_base if provider else "")
    has_video = provider.video_input if provider else True
    prompt = spec["prompt"] + "\n\nAttached files (in order):\n" + "\n".join(spec["files"])
    env = clean_env(home)
    setup_cmd = None
    stdin = ""
    if name == "claude":
        # The local adapter takes Messages requests. Only its short-lived key reaches the CLI.
        if not custom or not custom.startswith("http://127.0.0.1:") or not custom.endswith("/v1"):
            raise ValueError("Claude Code needs the local Messages adapter")
        env.update(
            ANTHROPIC_BASE_URL=custom[:-3],
            ANTHROPIC_AUTH_TOKEN=key,
            ANTHROPIC_MODEL=model,
            ANTHROPIC_DEFAULT_SONNET_MODEL=model,
            ANTHROPIC_DEFAULT_OPUS_MODEL=model,
            ANTHROPIC_DEFAULT_HAIKU_MODEL=model,
            ANTHROPIC_SMALL_FAST_MODEL=model,
            CLAUDE_CONFIG_DIR=str(home / ".claude"),
            CLAUDE_CODE_TMPDIR=env["TMPDIR"],
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
            DISABLE_AUTOUPDATER="1",
            CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
        )
        argv = [
            binary,
            "--print",
            "--model",
            model,
            "--output-format",
            "stream-json",
            "--verbose",
            "--no-session-persistence",
            "--bare",
            "--strict-mcp-config",
            "--permission-mode",
            "acceptEdits",
        ]
        argv.extend(["--effort", effort])
        if spec.get("isolated_media"):
            argv.extend(
                [
                    "--allowedTools",
                    "Bash(python3:*)",
                    "Bash(python:*)",
                    "Bash(sips:*)",
                    "Bash(ffmpeg:*)",
                    "Bash(file:*)",
                ]
            )
        stdin = prompt
    elif name == "antigravity":
        env["GEMINI_API_KEY"] = key
        if custom or spec.get("profile", "gemini") != "gemini":
            raise ValueError("Antigravity is reserved for the Gemini API")
        # On macOS the system proxy may not be exported to command-line tools.
        if sys.platform == "darwin" and not (env.get("HTTPS_PROXY") or env.get("https_proxy")):
            from urllib.parse import urlsplit
            from urllib.request import getproxies, proxy_bypass

            proxy = getproxies().get("https", "")
            u = urlsplit(proxy)
            if (
                u.scheme == "http"
                and u.hostname in ("127.0.0.1", "localhost", "::1")
                and not u.username
                and not u.password
                and not proxy_bypass("generativelanguage.googleapis.com")
            ):
                env["HTTPS_PROXY"] = proxy
        write_settings(
            home / ".gemini/antigravity-cli/settings.json",
            {
                "modelProvider": "gemini",
                "enableTerminalSandbox": True,
                "toolPermission": "proceed-in-sandbox",
            },
        )
        argv = [
            binary,
            "--model",
            model,
            "--effort",
            effort,
            "--output-format",
            "stream-json",
            "--no-server",
            "--sandbox",
            "--add-dir",
            str(cwd),
            "--prompt=" + prompt,
        ]
    elif name == "kimi":
        env.update(
            KIMI_CODE_HOME=str(home / ".kimi"),
            KIMI_MODEL_NAME=model,
            KIMI_MODEL_API_KEY=key,
            KIMI_MODEL_PROVIDER_TYPE="openai" if custom else "kimi",
            KIMI_MODEL_BASE_URL=url,
            KIMI_DISABLE_TELEMETRY="true",
            KIMI_CODE_NO_AUTO_UPDATE="true",
            KIMI_MODEL_THINKING_EFFORT=effort,
            KIMI_MODEL_MAX_CONTEXT_SIZE="1048576",
            KIMI_MODEL_CAPABILITIES="image_in,video_in,thinking"
            if has_video
            else "image_in,thinking",
        )
        if custom:
            env.pop("KIMI_MODEL_THINKING_EFFORT")
        else:
            env.update(KIMI_WEB_SEARCH_API_KEY=key, KIMI_WEB_SEARCH_BASE_URL=url + "/tools/search")
        argv = [binary, "--prompt", prompt, "--output-format", "stream-json"]
    elif name == "qwen":
        env.update(OPENAI_API_KEY=key, OPENAI_MODEL=model, OPENAI_BASE_URL=url)
        write_settings(
            home / ".qwen/settings.json",
            {
                # Even when the CLI has a narrower setting, the relay sets the wire value.
                "model": {"reasoningEffort": effort},
                "memory": {"enableManagedAutoMemory": False, "enableManagedAutoDream": False},
            },
        )
        # Headless Qwen hides the shell unless a command is listed. Only the version
        # probe is pre-approved. Other invocations go through Qwen’s own classifier.
        argv = [
            binary,
            "--auth-type",
            "openai",
            "--approval-mode",
            "auto",
            "--allowed-tools",
            "run_shell_command(ffmpeg -version)",
            "--model",
            model,
            "--output-format",
            "json",
            "--prompt=" + prompt,
        ]
    elif name == "minimax":
        env.update(
            MINIMAX_DATA_DIR=str(home / ".mcode"),
            MCODE_PROVIDER_API_KEY=key,
            MCODE_DISABLE_TELEMETRY="1",
            DO_NOT_TRACK="1",
        )
        # Equivalent to provider add --use, without a paid connection probe for every question.
        selected = "custom_provider:evaluation/" + model
        provider = {
            "name": "evaluation",
            "kind": "custom",
            "enabled": True,
            "api": "openai-completions",
            "options": {"baseURL": url, "authMode": "api-key", "apiKey": key},
            "models": {
                model: {
                    "limit": {"context": 1000000},
                    "capabilities": {"support_image": True, "support_video": has_video},
                    "reasoning": True,
                    "thinking_config": {"mode": "switchable", "default_value": "true"},
                }
            },
        }
        write_settings(
            home / ".mcode/config.yaml",
            {
                "dataContribution": {"enabled": False},
                "telemetry": {"enabled": False},
                "defaultModel": selected,
                "custom_provider": {"evaluation": provider},
            },
        )
        argv = [
            binary,
            "exec",
            "--no-ptc",
            "--permission",
            "smart",
            "--model",
            selected,
            "--output-format",
            "stream-json",
        ]
        for file in spec["files"]:
            suffix = Path(file).suffix.lower()
            if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif"} or (
                has_video and suffix in {".mp4", ".mov", ".webm"}
            ):
                argv.extend(["--file", file])
        argv.extend(["--", prompt])
    elif name == "deepseek":
        env["DSH_HOME"] = str(home / ".dsh")
        env["EVAL_RELAY_KEY" if custom else "DEEPSEEK_API_KEY"] = key
        patch = home / "config-patch.yaml"
        write_settings(patch, deepseek_patch(model, effort, custom))
        argv = [
            binary,
            "--profile",
            "headless",
            "--patch",
            str(patch),
            "--permission-mode",
            "workspace-write",
            "--approval-policy",
            "never",
            "--json",
            "-",
        ]
        stdin = prompt
    elif name == "zcode":
        path = home / ".zcode/personal.json"
        env.update(
            ZCODE_DATA_BASE_DIR=str(home),
            ZCODE_STORAGE_DIR=str(path.parent),
            ZCODE_PERSONAL_PROVIDER_CONFIG_FILE=str(path),
        )
        config = {
            "group": "standard-personal",
            "access": {"type": "api-key", "apiKey": key},
            "api": {
                "type": "openai-chat-completions" if custom else "anthropic-messages",
                "baseUrl": url,
            },
            "personalModelIds": [model],
        }
        rules = [{"providerId": "evaluation", "providerName": "Evaluation", "config": config}]
        write_settings(
            path,
            {
                "schemaVersion": 1,
                "config": {
                    "providerConfigRules": {"providerRules": rules},
                    "modelConfigRules": {"providerModelRules": [], "manualProviderModelRules": []},
                    "defaultModelSelection": {"providerId": "evaluation", "modelId": model},
                },
            },
        )
        argv = [
            binary,
            "--cwd",
            str(cwd),
            "--output-format",
            "stream-json",
            "--no-color",
            "--disallowed-tools",
            "AskUserQuestion EnterPlanMode ExitPlanMode",
            "--prompt=" + prompt,
        ]
    return env, setup_cmd, argv, stdin


def visible(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(
            p.get("text", "")
            for p in value
            if isinstance(p, dict) and p.get("type") in ("text", "output_text")
        )
    return ""


class AntigravityPermissionError(ValueError):
    """Unattended tool approval prevented a final answer."""


class IncompleteClaudeTurn(ValueError):
    """The CLI did not yield a usable final answer. Only fixed diagnostics go to the runner."""


def parse_output(name, stdout):
    answer, model, usage, events = "", None, {}, []
    completed = False
    denials = 0
    if name == "deepseek":
        # Preserve just the final text, per-step token totals and tool names.
        # Intermediate reasoning, file contents and tool arguments stay transient.
        for line in stdout.splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            kind = event.get("type")
            if kind == "tool_call" and isinstance(event.get("tool"), str):
                events.append(event["tool"])
            if kind == "status" and isinstance(event.get("usage"), dict):
                for key in ("inputTokens", "outputTokens"):
                    count = event["usage"].get(key)
                    if isinstance(count, int):
                        usage[key] = usage.get(key, 0) + count
            if kind == "final":
                if (event.get("reason") or {}).get("kind") != "completed":
                    raise ValueError("Unfinished DeepSeek turn")
                answer = event.get("text") or ""
    else:
        try:
            data = json.loads(stdout)
            records = data if isinstance(data, list) else [data]
        except ValueError:
            records = []
            for line in stdout.splitlines():
                try:
                    records.append(json.loads(line))
                except ValueError:
                    continue
        for event in records:
            if not isinstance(event, dict):
                continue
            if name == "antigravity" and "event" in event:
                kind = event["event"]
                item = event.get(kind) or {}
                if kind == "step_update" and item.get("state") == "DONE":
                    tool = (item.get("tool_info") or {}).get("name")
                    if isinstance(tool, str) and re.fullmatch(r"[\w.-]{1,100}", tool):
                        events.append(tool)
                if kind != "result":
                    continue
                event = item
            if name == "antigravity":
                denials = len(event.get("denied_actions") or [])
                if denials and not (event.get("response") or "").strip():
                    raise AntigravityPermissionError(
                        "Antigravity denied a tool and returned no answer. Check terminal sandbox availability."
                    )
            if name == "claude" and event.get("type") == "result":
                if event.get("subtype") != "success" or event.get("is_error"):
                    raise IncompleteClaudeTurn("Claude Code reported an unsuccessful result.")
                if event.get("stop_reason") in ("max_tokens", "tool_use"):
                    raise IncompleteClaudeTurn("Claude Code stopped before the final answer.")
                completed = True
                denials = len(event.get("permission_denials") or [])
                answer = visible(event.get("result"))
                usage = event.get("usage") or usage
                break
            if name == "zcode" and event.get("type") == "tool.updated":
                info = event.get("payload") or {}
                tool = info.get("toolName")
                if (
                    "startedAt" in info
                    and isinstance(tool, str)
                    and re.fullmatch(r"[\w.-]{1,100}", tool)
                ):
                    events.append(tool)
                continue
            if name == "minimax" and event.get("type") == "item.completed":
                tool = ((event.get("item") or {}).get("toolCall") or {}).get("name")
                if isinstance(tool, str) and re.fullmatch(r"[\w.-]{1,100}", tool):
                    events.append(tool)
                continue
            if name == "minimax" and event.get("type") == "exec.completed":
                result = event.get("result") or {}
                if result.get("status") != "succeeded" or not isinstance(result.get("output"), str):
                    raise ValueError("Unfinished MiniMax turn")
                answer = result["output"]
                model = (result.get("model") or {}).get("modelId")
                usage = result.get("usage") or usage
                continue
            if name == "antigravity" and event.get("status") != "SUCCESS":
                raise ValueError("Unfinished CLI turn")
            # A tool or API call can fail and recover within the same CC turn.
            # Only a successful terminal result is eligible as its answer.
            if name == "claude":
                if event.get("type") != "assistant":
                    continue
            elif (
                event.get("is_error")
                or event.get("type") == "error"
                or str(event.get("status", "")).lower()
                in ("error", "failed", "cancelled", "failure")
            ):
                raise ValueError("CLI error event")
            msg = event.get("message")
            msg = msg if isinstance(msg, dict) else event
            final = event.get("response") or event.get("result")
            if event.get("type") in ("result", "final", None) and isinstance(final, str):
                answer = final
            elif msg.get("role") == "assistant" or event.get("type") == "assistant":
                answer = visible(msg.get("content")) if not msg.get("tool_calls") else ""
            if isinstance(msg.get("model"), str) and (
                msg.get("role") == "assistant" or event.get("type") in ("result", "final", None)
            ):
                model = msg["model"]
            block = msg.get("usage") or event.get("usage")
            if isinstance(block, dict):
                if name == "minimax":
                    for k in ("inputTokens", "cacheReadTokens", "outputTokens"):
                        if isinstance(block.get(k), int):
                            usage[k] = usage.get(k, 0) + block[k]
                else:
                    usage = block
            blocks = msg.get("content")
            if isinstance(blocks, list):
                for part in blocks:
                    if isinstance(part, dict) and part.get("type") == "tool_use":
                        tool = part.get("name")
                        if isinstance(tool, str) and re.fullmatch(r"[\w.-]{1,100}", tool):
                            events.append(tool)
            for call in msg.get("tool_calls") or []:
                tool = (call.get("function") or call).get("name")
                if isinstance(tool, str) and re.fullmatch(r"[\w.-]{1,100}", tool):
                    events.append(tool)
    if name == "minimax" and "inputTokens" in usage:
        usage["inputTokens"] += usage.get("cacheReadTokens", 0)
    if name == "claude" and not completed:
        raise IncompleteClaudeTurn("Claude Code did not emit a terminal result.")
    if name == "claude" and not answer.strip():
        raise IncompleteClaudeTurn("Claude Code returned an empty final answer.")
    if not answer.strip():
        raise ValueError("Missing final response")
    return {
        "raw_response": answer,
        "resolved_model": model,
        "output_files": [],
        "tool_calls": events or None,
        **({"permission_denials": denials} if name in ("claude", "antigravity") else {}),
        "token_usage": {
            "input": usage.get(
                "input_tokens", usage.get("inputTokens", usage.get("prompt_tokens"))
            ),
            "output": usage.get(
                "output_tokens", usage.get("outputTokens", usage.get("completion_tokens"))
            ),
        },
    }


def invoke(spec, home, cwd, command):
    if not spec.get("base"):
        if spec["name"] != "antigravity" or spec.get("profile") != "gemini":
            raise ValueError("Missing upstream for this model and harness")
        return run_cli(spec, home, cwd, command)
    if __package__:
        from .relay import Relay
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from relay import Relay
    with Relay(spec) as relay:
        try:
            record = run_cli(relay.local, home, cwd, command)
        except (subprocess.CalledProcessError, ValueError):
            if relay.last_status and relay.last_status >= 400:
                raise GatewayStatus(relay.last_status) from None
            raise
        if not relay.trace or relay.last_status != 200:
            raise GatewayStatus(relay.last_status or 502)
        record.update(relay.summary())
        resolved = model_key(record.get("resolved_model"))
        if resolved and spec.get("profile") and resolved != spec["profile"]:
            raise ValueError("Upstream returned a different model")
        if record.get("permission_denials"):
            record["gateway"]["tool_warnings"].append("CLAUDE_PERMISSION_DENIED")
        if spec["key"] in json.dumps(record, ensure_ascii=False):
            raise ValueError("Credential detected in result")
        return record


class GatewayStatus(Exception):
    pass


def run_cli(spec, home, cwd, command):
    env, init, args, stdin = setup(spec, home, cwd)
    if (spec.get("base") or "").startswith("http://127.0.0.1:"):
        for var in ("NO_PROXY", "no_proxy"):
            env[var] = (env.get(var, "") + ",localhost,127.0.0.1").strip(",")
    if spec.get("media_bin"):
        env["PATH"] = spec["media_bin"] + os.pathsep + env["PATH"]
    if command:
        env["PATH"] = str(Path(command[0]).parent) + os.pathsep + env["PATH"]

    if spec.get("isolated_media") and spec["name"] in ("minimax", "claude"):
        from .media_sandbox import prepare

        command = prepare(home, cwd, command, spec, env)

    def run(argv, text):
        argv = [*command, *argv[1:]] if command else argv
        return subprocess.run(
            argv,
            cwd=cwd,
            env=env,
            input=text,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=True,
        )

    if init:
        run(init, "")
    res = run(args, stdin)
    record = parse_output(spec["name"], res.stdout)
    if spec.get("isolated_media"):
        record["media_sandbox"] = "macos-local-python-ffmpeg"
    if spec["key"] in json.dumps(record, ensure_ascii=False):
        raise ValueError("Credential detected in result")
    return record


def main():
    os.umask(0o077)
    spec = json.load(sys.stdin)
    print(json.dumps(invoke(spec, Path.home(), Path.cwd(), None)))


if __name__ == "__main__":
    try:
        main()
    except GatewayStatus as exc:
        sys.exit(f"Gateway HTTP {exc.args[0]}")
    except subprocess.CalledProcessError as exc:
        sys.exit(f"native process exit {exc.returncode}")
    except Exception:  # noqa: BLE001 — never print worker tracebacks containing credentials
        sys.exit("native response or configuration error")
