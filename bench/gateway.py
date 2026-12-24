"""Chat Completions only. No automatic provider fallback or operator-supplied system prompt."""

from .common import CallError


class Gateway:
    def __init__(self, key, base, model, effort=None, web=False, timeout=None):
        try:
            import httpx
            from openai import OpenAI
        except ImportError:
            raise ValueError("Install requirements.txt or run with .venv/bin/python") from None
        self.key = key
        self.client = OpenAI(
            api_key=key,
            base_url=base,
            max_retries=0,
            timeout=timeout,
            http_client=httpx.Client(timeout=timeout, follow_redirects=False),
        )
        self.model = model
        self.options = {}
        if effort:
            self.options["reasoning_effort"] = effort
        if web:
            self.options["web_search_options"] = {}

    def close(self):
        self.client.close()

    def models(self):
        ids = sorted(m.id for m in self._request(self.client.models.list))
        if any(self.key in mid for mid in ids):
            raise CallError("Credential detected in model IDs", fatal=True)
        return ids

    @staticmethod
    def _request(call):
        from openai import APIConnectionError, APIStatusError, OpenAIError

        try:
            return call()
        except APIStatusError as e:
            code = e.status_code
            hint = {
                400: "unsupported payload or model parameters",
                401: "check API key",
                402: "payment required",
                403: "access denied",
                404: "check endpoint/model",
                413: "payload too large",
                422: "unsupported input",
                429: "quota or rate limit",
            }
            raise CallError(
                f"HTTP {code} {hint.get(code, '')}".strip(),
                retryable=code in {408, 409, 429} or code >= 500,
                fatal=code in {401, 402, 403, 404},
            ) from None
        except APIConnectionError:
            raise CallError("Connection or transport timeout", retryable=True) from None
        except (OpenAIError, ValueError, AttributeError, TypeError):
            raise CallError(
                "Unexpected gateway response. Check Chat Completions compatibility."
            ) from None

    def ask(self, parts):
        completion = self._request(
            lambda: self.client.chat.completions.create(
                model=self.model,
                stream=False,
                messages=[{"role": "user", "content": parts}],
                **self.options,
            )
        )
        if not getattr(completion, "choices", None):
            raise CallError("Missing completion choices", retryable=True)
        choice = completion.choices[0]
        if choice.finish_reason not in ("stop", "end_turn"):
            raise CallError("No complete final answer (truncated, filtered or tool call pending)")
        msg = choice.message
        answer = getattr(msg, "content", None)
        if getattr(msg, "refusal", None):
            raise CallError("Explicit model refusal; inspect before repeating")
        if not isinstance(answer, str) or not answer.strip():
            raise CallError("Empty final answer", retryable=True)
        model = getattr(completion, "model", None)
        if model is not None and not isinstance(model, str):
            raise CallError("Invalid model identifier in response")
        if self.key in answer or self.key in (model or ""):
            raise CallError("Credential detected in response", fatal=True)
        usage = getattr(completion, "usage", None)
        events = []
        for annotation in getattr(msg, "annotations", []) or []:
            if getattr(annotation, "type", None) == "url_citation":
                events.append("url_citation")
        return {
            "raw_response": answer,
            "resolved_model": model,
            "token_usage": {
                "input": getattr(usage, "prompt_tokens", None),
                "output": getattr(usage, "completion_tokens", None),
            },
            "tool_calls": events or None,
            "output_files": [],
        }
