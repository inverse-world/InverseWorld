"""Per-question tool telemetry. Never persist call IDs, arguments, outputs or errors."""

import re
from collections import Counter


def _id(data):
    return next(
        (
            data[k]
            for k in ("tool_call_id", "tool_use_id", "toolCallId", "call_id", "callId", "id")
            if isinstance(data.get(k), str) and data[k]
        ),
        None,
    )


def _outcome(data):
    status = str(data.get("status") or data.get("state") or "").lower()
    error = data.get("error")
    code = error.get("code") if isinstance(error, dict) else data.get("code")
    if status in ("denied", "permission_denied", "rejected") or code in (
        "EACCES",
        "EPERM",
        "PERMISSION_DENIED",
        "PERMISSION_CONFIRMATION_UNAVAILABLE",
        "TOOL_PERMISSION_DENIED",
    ):
        return "denied"
    if data.get("timedOut") is True or (
        isinstance(data.get("exitCode"), int) and data["exitCode"] != 0
    ):
        return "failed"
    if error or status in ("error", "failed", "failure", "cancelled", "canceled"):
        return "failed"
    for key in ("is_error", "isError"):
        if isinstance(data.get(key), bool):
            return "failed" if data[key] else "succeeded"
    if isinstance(data.get("success"), bool):
        return "succeeded" if data["success"] else "failed"
    if status in ("success", "succeeded", "completed", "done"):
        return "succeeded"
    return "unknown"


class ToolLedger:
    """Merge replayed chat history and CLI lifecycle events using the original call ID."""

    def __init__(self):
        self.calls = {}
        self.unidentified = False
        self.denial_list = False
        self.observed = False

    def add(self, call_id, name=None, state="unknown"):
        if not call_id or not isinstance(call_id, str):
            self.unidentified = True
            return
        item = self.calls.setdefault(call_id, {"name": None, "status": "unknown"})
        if isinstance(name, str) and re.fullmatch(r"[\w.-]{1,100}", name):
            item["name"] = name
        # A repeated start or a generic failure must never erase a specific denial.
        priority = ("unknown", "succeeded", "failed", "denied")
        if priority.index(state) > priority.index(item["status"]):
            item["status"] = state

    def message(self, msg, *, source=None):
        for call in msg.get("tool_calls") or []:
            if isinstance(call, dict):
                self.add(_id(call), (call.get("function") or call).get("name"))
        content = msg.get("content")
        if msg.get("role") == "tool":
            state = _outcome(msg)
            if isinstance(content, str) and content.startswith(
                "PERMISSION_CONFIRMATION_UNAVAILABLE:"
            ):
                state = "denied"
            if source == "kimi" and state == "unknown":
                # Kimi strips the error flag from stdout. The 2.10.2 provider
                # message has a time header and an explicit failure sentinel.
                text = content
                if isinstance(text, list) and text and isinstance(text[0], dict):
                    text = text[0].get("text")
                if isinstance(text, str) and re.match(r"^Wall time: \d+\.\d+ seconds\n", text):
                    header = text[:128].partition("\n")[2]
                    state = (
                        "failed"
                        if header.startswith("<system>ERROR: Tool execution failed.")
                        else "succeeded"
                    )
            self.add(_id(msg), msg.get("name"), state)
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    self.add(_id(block), block.get("name"))
                if block.get("type") == "tool_result":
                    # In a Messages tool_result, is_error defaults to false.
                    self.add(
                        _id(block),
                        state=_outcome(block)
                        if any(k in block for k in ("is_error", "isError", "error", "status"))
                        else "succeeded",
                    )

    def observe(self, name, event):
        kind = event.get("type")
        msg = event.get("message")
        self.message(msg if isinstance(msg, dict) else event)
        if isinstance(event.get("permission_denials"), list):
            self.denial_list = True
            for denial in event["permission_denials"]:
                if isinstance(denial, dict):
                    self.add(_id(denial), denial.get("tool_name"), "denied")
                else:
                    self.unidentified = True
        payload = event.get("payload") or event
        if kind in ("permission.denied", "permission_denied") or (
            kind == "permission.resolved" and payload.get("decision") == "deny"
        ):
            self.add(_id(payload), payload.get("toolName"), "denied")
        if name == "zcode" and kind == "tool.updated":
            # ZCode also emits an aggregate batch event, which is not a call.
            if payload.get("kind") == "batch":
                return
            state = _outcome(payload)
            if payload.get("kind") == "error" and state == "unknown":
                state = "failed"
            result = payload.get("result")
            if isinstance(result, dict) and state == "unknown":
                # The wrapper can succeed even when its command exits nonzero.
                detail = (result.get("perf") or {}).get("detail") or {}
                command = detail.get("command") or {}
                state = _outcome(result)
                command_state = _outcome(command) if isinstance(command, dict) else "unknown"
                if command_state in ("denied", "failed") and state != "denied":
                    state = command_state
            self.add(_id(payload), payload.get("toolName"), state)
        if name == "minimax" and kind in ("item.started", "item.completed"):
            item = event.get("item") or {}
            call = item.get("toolCall") or {}
            if call:
                output = call.get("output") or {}
                details = output.get("details") if isinstance(output, dict) else None
                execution = (details or {}).get("execution") or {}
                state = _outcome({**item, **call, **execution})
                if state == "unknown" and kind == "item.completed":
                    state = {2: "succeeded", 3: "failed"}.get(call.get("status"), "unknown")
                self.add(_id(call) or _id(item), call.get("name"), state)
        if kind in ("tool_call", "tool_result", "tool_use"):
            state = _outcome(event)
            call_id = _id(event)
            # DSH "completed" describes the tool wrapper, even for a nonzero shell exit.
            if name == "deepseek" and kind == "tool_result" and state == "succeeded":
                tool = self.calls.get(call_id, {}).get("name")
                result = event.get("result")
                if (
                    tool == "bash"
                    and isinstance(result, str)
                    and re.search(r"(?:^|\n)\[exit code: -?[1-9]\d*\]\s*$", result)
                ):
                    state = "failed"
            self.add(call_id, event.get("tool") or event.get("name"), state)

    def result(self):
        events = list(self.calls.values())
        counts = Counter(e["status"] for e in events)
        tracked = not self.unidentified and (self.observed or bool(events) or self.denial_list)
        complete = tracked and not counts["unknown"]
        denials = counts["denied"] if tracked and (complete or self.denial_list) else None
        return {
            "tool_calls": [e["name"] for e in events] if tracked else None,
            "tool_events": events if tracked or events else None,
            "tool_stats": {
                "calls": len(events) if tracked else None,
                "succeeded": counts["succeeded"] if complete else None,
                "failed": counts["failed"] if complete else None,
                "denied": denials,
                "unknown": counts["unknown"] if tracked else None,
            },
            "permission_denials": denials,
        }


def summarize(rows):
    """Do not treat incomplete or legacy measurements as zeros."""
    rows = list(rows)
    result = {"responses": len(rows)}
    for key in ("calls", "succeeded", "failed", "denied", "unknown"):
        values = [(row.get("tool_stats") or {}).get(key) for row in rows]
        known = [v for v in values if v is not None]
        result[key] = {"total": sum(known) if known else None, "responses_measured": len(known)}
    return result
