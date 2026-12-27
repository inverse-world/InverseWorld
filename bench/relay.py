"""A per-trial, single-model adapter for local OpenAI-compatible native CLIs."""

import http.client
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

if __package__:
    from .tools import ToolLedger
else:
    from tools import ToolLedger

# One release can be served under either its gateway ID or its Ark ID.
# Match the exact dated release only, and keep the raw IDs for audit.
DEEPSEEK_1214 = "deepseek-v4.1-flash-1214"
DEEPSEEK_1214_IDS = {DEEPSEEK_1214, "deepseek-v4-1-flash-261214"}


class ModelMismatch(ValueError):
    pass


class Relay:
    """Keep the gateway credential out of the CLI and make the requested effort observable."""

    def __init__(self, spec):
        self.spec = spec
        self.token = secrets.token_urlsafe(30)
        self.trace = []
        self.tools = ToolLedger()
        self.upstream = urlsplit(spec["base"])
        self.last_status = None
        self.claude = None
        if spec["name"] == "claude":
            if __package__:
                from .claude import ClaudeBridge
            else:
                from claude import ClaudeBridge
            self.claude = ClaudeBridge()

    def __enter__(self):
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def serve(self):
                auth = self.headers.get("Authorization", "")
                if not secrets.compare_digest(auth, "Bearer " + parent.token):
                    return self.send_error(401)
                path = urlsplit(self.path).path
                if self.command == "GET" and path == "/v1/models":
                    data = {
                        "object": "list",
                        "data": [{"id": parent.spec["model"], "object": "model"}],
                    }
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    return self.wfile.write(json.dumps(data).encode())
                endpoint = "/v1/messages" if parent.claude else "/v1/chat/completions"
                if self.command != "POST" or path != endpoint:
                    return self.send_error(404)
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 512 * 1024 * 1024:
                        return self.send_error(411 if not size else 413)
                    data = json.loads(self.rfile.read(size))
                    if data.get("model") != parent.spec["model"]:
                        return self.send_error(400, "Unexpected model for this trial")
                    parent.forward(self, data)
                except (BrokenPipeError, ConnectionResetError):
                    pass
                except (
                    OSError,
                    ValueError,
                    http.client.HTTPException,
                    TypeError,
                    AttributeError,
                    KeyError,
                    IndexError,
                ):
                    self.send_error(502, "Gateway connection or payload error")

            do_GET = do_POST = serve

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()
        self.local = dict(
            self.spec, key=self.token, base=f"http://127.0.0.1:{self.server.server_port}/v1"
        )
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def summary(self):
        requests = [x for x in self.trace if x.get("status") == 200]
        answers = [x for x in requests if not x["permission_check"]]
        result = {
            "gateway": {
                "requests": len(requests),
                "permission_checks": len(requests) - len(answers),
                "efforts_sent": list(dict.fromkeys(x["sent_effort"] for x in answers)),
                "effort_adjusted": any(x["sent_effort"] != x["cli_effort"] for x in answers),
                "input_types": sorted({media for x in requests for media in x["media"]}),
                "tool_warnings": sorted({warning for x in requests for warning in x["warnings"]}),
                "search_tools_offered": sorted(
                    {
                        t
                        for x in requests
                        for t in x["tools"]
                        if t
                        and t.lower().replace("_", "") in ("websearch", "searchweb", "searchengine")
                    }
                ),
            }
        }
        models = sorted({x["returned_model"] for x in requests if x.get("returned_model")})
        if models:
            result["gateway"]["returned_model_ids"] = models
        if self.spec["model"] == DEEPSEEK_1214 and models and set(models) <= DEEPSEEK_1214_IDS:
            result["resolved_model"] = DEEPSEEK_1214
        elif len(models) == 1:
            result["resolved_model"] = models[0]
        elif len(models) > 1:
            raise ModelMismatch("Gateway returned multiple unrecognized model IDs in one trial.")
        if requests and all(len(x.get("usage", {})) == 2 for x in requests):
            result["token_usage"] = {
                "input": sum(x["usage"]["prompt_tokens"] for x in requests),
                "output": sum(x["usage"]["completion_tokens"] for x in requests),
            }
        return result

    def forward(self, handler, data):
        # Keep original Messages blocks until their structured error flags are counted.
        original = data.get("messages") or []
        if self.claude:
            cli_stream = bool(data.get("stream"))
            data = self.claude.request(data)
        target = self.upstream
        connection = (
            http.client.HTTPSConnection if target.scheme == "https" else http.client.HTTPConnection
        )
        conn = connection(target.hostname, target.port, timeout=None)
        event = {
            "model": data["model"],
            "cli_effort": data.get("reasoning_effort"),
            "stream": bool(data.get("stream")),
            "tools": [x.get("function", {}).get("name") for x in data.get("tools") or []],
            "media": sorted(
                {
                    part.get("type")
                    for m in data.get("messages", [])
                    if isinstance(m.get("content"), list)
                    for part in m["content"]
                    if isinstance(part, dict)
                    and part.get("type") in ("image_url", "video_url", "input_audio", "audio_url")
                }
            ),
        }
        # Record only fixed diagnostics, never prompts, tool arguments, results or credentials.
        warnings = set()
        for msg in data.get("messages") or []:
            if msg.get("role") != "tool":
                continue
            body = msg.get("content")
            if not isinstance(body, str):
                continue
            for marker in ("MATRIX_TOOL_AUTH_REQUIRED", "PERMISSION_CONFIRMATION_UNAVAILABLE"):
                if body.startswith(marker + ":"):
                    warnings.add(marker)
        event["warnings"] = warnings
        effort = self.spec["effort"]
        # Qwen's own command-safety classifier requires thinking disabled.
        permission_check = (
            self.spec["name"] == "qwen"
            and data.get("tool_choice") == "required"
            and (data.get("chat_template_kwargs") or {}).get("enable_thinking") is False
            and "respond_in_schema" in event["tools"]
        )
        event["permission_check"] = permission_check
        if not permission_check:
            self.tools.observed = True
            for msg in original:
                self.tools.message(msg, source=self.spec["name"])
        if effort != "provider-default" and not permission_check:
            data["reasoning_effort"] = effort
            for field, key in (
                ("reasoning", "effort"),
                ("chat_template_kwargs", "reasoning_effort"),
            ):
                if isinstance(data.get(field), dict) and key in data[field]:
                    data[field][key] = effort
            # Remove contradictory client switches that would disable the model's thinking.
            for opts in (data, data.get("chat_template_kwargs")):
                if isinstance(opts, dict) and opts.get("enable_thinking") is False:
                    opts["enable_thinking"] = True
            if (
                isinstance(data.get("thinking"), dict)
                and data["thinking"].get("type") == "disabled"
            ):
                data.pop("thinking")
        event["sent_effort"] = data.get("reasoning_effort")
        self.trace.append(event)
        try:
            conn.request(
                "POST",
                target.path.rstrip("/") + "/chat/completions",
                json.dumps(data, ensure_ascii=False).encode(),
                {
                    "Authorization": "Bearer " + self.spec["key"],
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream" if data.get("stream") else "application/json",
                },
            )
            response = conn.getresponse()
            self.last_status = event["status"] = response.status
            if self.claude and response.status == 200:
                try:
                    message = self.claude.message(json.load(response), event)
                except (KeyError, IndexError, TypeError, ValueError, AttributeError):
                    self.last_status = event["status"] = 502
                    raise
                self.claude.send(handler, message, cli_stream)
                return
            handler.send_response(response.status)
            handler.send_header(
                "Content-Type", response.getheader("Content-Type", "application/json")
            )
            handler.end_headers()
            if response.status != 200:
                handler.wfile.write(
                    json.dumps(
                        {"error": {"message": f"Gateway returned HTTP {response.status}"}}
                    ).encode()
                )
                return
            for line in response:
                handler.wfile.write(line)
                if line.startswith(b"data:") or not event["stream"]:
                    try:
                        chunk = json.loads(line[5:].strip() if line.startswith(b"data:") else line)
                    except ValueError:
                        continue
                    if isinstance(chunk, dict) and isinstance(chunk.get("model"), str):
                        event["returned_model"] = chunk["model"]
                    if isinstance(chunk, dict) and isinstance(chunk.get("usage"), dict):
                        event["usage"] = {
                            k: v
                            for k, v in chunk["usage"].items()
                            if k in ("prompt_tokens", "completion_tokens") and isinstance(v, int)
                        }
        finally:
            conn.close()
