"""Adapt Claude Code's local Messages protocol to the selected Chat Completions API per trial."""

import json
import secrets


def _blocks(value):
    if isinstance(value, str):
        return [{"type": "text", "text": value}]
    return value or []


def _text(blocks):
    return "\n".join(b["text"] for b in blocks if b.get("type") == "text")


def _image(block):
    src = block["source"]
    if src.get("type") != "base64" or not src["media_type"].startswith("image/"):
        raise ValueError("Expected inline image from Claude Code")
    url = f"data:{src['media_type']};base64,{src['data']}"
    return {"type": "image_url", "image_url": {"url": url}}


def _encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


class ClaudeBridge:
    """No second model or agent loop. Claude Code decides which tools to call."""

    def __init__(self):
        # Some providers require additional context on prior assistant tool calls.
        # Keep it inside the trial, keyed by the original tool call ID.
        self.history = {}

    def request(self, body):
        messages = []
        system = _text(_blocks(body.get("system")))
        if system:
            messages.append({"role": "system", "content": system})
        for message in body["messages"]:
            parts = _blocks(message.get("content"))
            if message["role"] == "assistant":
                calls = [
                    {
                        "type": "function",
                        "id": b["id"],
                        "function": {"name": b["name"], "arguments": _encode(b["input"])},
                    }
                    for b in parts
                    if b["type"] == "tool_use"
                ]
                msg = {"role": "assistant", "content": _text(parts)}
                if calls:
                    msg["tool_calls"] = calls
                    for call in calls:
                        prior = self.history.get(call["id"], {})
                        if "reasoning_content" in prior:
                            msg["reasoning_content"] = prior["reasoning_content"]
                        if "extra_content" in prior:
                            call["extra_content"] = prior["extra_content"]
                messages.append(msg)
                continue

            # OpenAI tool results carry text. Attach screenshots and read images
            # as a user turn after all the corresponding tool results.
            content = []
            for b in parts:
                if b["type"] == "tool_result":
                    items = _blocks(b.get("content"))
                    text = _text(items)
                    if b.get("is_error"):
                        text = "Tool error: " + text
                    if not text and any(x["type"] == "image" for x in items):
                        text = "Image attached."
                    messages.append(
                        {"role": "tool", "tool_call_id": b["tool_use_id"], "content": text}
                    )
                    content.extend(_image(x) for x in items if x["type"] == "image")
                elif b["type"] == "text":
                    content.append({"type": "text", "text": b["text"]})
                elif b["type"] == "image":
                    content.append(_image(b))
                else:
                    raise ValueError("Unsupported input block from Claude Code")
            if content:
                value = (
                    content if any(x["type"] == "image_url" for x in content) else _text(content)
                )
                messages.append({"role": "user", "content": value})
        out = {
            "model": body["model"],
            "messages": messages,
            "stream": False,
            "max_tokens": min(body.get("max_tokens") or 64000, 64000),
        }
        tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t["input_schema"],
                },
            }
            for t in body.get("tools", [])
            if "input_schema" in t
        ]
        if tools:
            out["tools"] = tools
            choice = body.get("tool_choice") or {}
            if choice.get("type") == "tool":
                out["tool_choice"] = {"type": "function", "function": {"name": choice["name"]}}
            elif choice.get("type") in ("any", "none"):
                out["tool_choice"] = "required" if choice["type"] == "any" else "none"
        for field in ("temperature", "top_p"):
            if field in body:
                out[field] = body[field]
        if body.get("stop_sequences"):
            out["stop"] = body["stop_sequences"]
        return out

    def message(self, data, event):
        choice = data["choices"][0]
        if choice.get("finish_reason") not in ("stop", "tool_calls"):
            raise ValueError("Unfinished model completion")
        msg = choice["message"]
        blocks = []
        if msg.get("content"):
            blocks.append({"type": "text", "text": msg["content"]})
        calls = msg.get("tool_calls") or []
        for call in calls:
            fn = call["function"]
            args = json.loads(fn.get("arguments") or "{}")
            if not isinstance(args, dict):
                raise TypeError("Invalid tool arguments")
            prior = {}
            if isinstance(msg.get("reasoning_content"), str):
                prior["reasoning_content"] = msg["reasoning_content"]
            if isinstance(call.get("extra_content"), dict):
                prior["extra_content"] = call["extra_content"]
            self.history[call["id"]] = prior
            blocks.append({"type": "tool_use", "id": call["id"], "name": fn["name"], "input": args})
        if not blocks:
            raise ValueError("Empty model completion")
        model = data.get("model") or event["model"]
        event["returned_model"] = model
        usage = data.get("usage") or {}
        event["usage"] = {
            k: usage[k]
            for k in ("prompt_tokens", "completion_tokens")
            if isinstance(usage.get(k), int)
        }
        return {
            "type": "message",
            "role": "assistant",
            "id": "msg_" + secrets.token_hex(12),
            "model": model,
            "content": blocks,
            "stop_reason": "tool_use" if calls else "end_turn",
            "stop_sequence": None,
            "usage": {
                "input_tokens": usage.get("prompt_tokens", 0),
                "output_tokens": usage.get("completion_tokens", 0),
            },
        }

    @staticmethod
    def send(handler, message, stream):
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream" if stream else "application/json")
        handler.end_headers()
        if not stream:
            handler.wfile.write(_encode(message).encode())
            return

        def emit(kind, **fields):
            payload = _encode(dict(type=kind, **fields))
            handler.wfile.write(f"event: {kind}\ndata: {payload}\n\n".encode())

        emit(
            "message_start",
            message=dict(
                message, content=[], stop_reason=None, usage=dict(message["usage"], output_tokens=0)
            ),
        )
        for index, block in enumerate(message["content"]):
            if block["type"] == "tool_use":
                start = dict(block, input={})
                delta = {"type": "input_json_delta", "partial_json": _encode(block["input"])}
            else:
                start = {"type": "text", "text": ""}
                delta = {"type": "text_delta", "text": block["text"]}
            emit("content_block_start", index=index, content_block=start)
            emit("content_block_delta", index=index, delta=delta)
            emit("content_block_stop", index=index)
        emit(
            "message_delta",
            delta={"stop_reason": message["stop_reason"], "stop_sequence": None},
            usage={"output_tokens": message["usage"]["output_tokens"]},
        )
        emit("message_stop")
