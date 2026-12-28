# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""The requests to the AI, with the official SDK of its provider.

The library is imported when the first question goes out: without it (or without a key)
the assistant works the same with its guides.
"""

import time
from dataclasses import dataclass

# The user is waiting: better the guides than an answer that does not come.
TIMEOUT = 30.0
RETRIES = 1


class AiError(Exception):
    """The AI could not answer. ``code`` says why (see ``_status_code``)."""

    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


@dataclass
class Call:
    """What one request has used, for the log."""

    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write: int = 0
    cache_read: int = 0
    seconds: float = 0.0


def _status_code(status, kind, detail):
    """Why the API has said no, in one word."""
    if "credit balance" in detail.lower() or status == 402:
        return "credit"
    codes = {401: "key", 403: "key", 404: "model", 413: "too_long", 429: "busy"}
    if status in codes:
        return codes[status]
    if status >= 500 or kind == "overloaded_error":
        return "busy"
    return "request"


class AiClient:
    """One model with one key.

    :param client: a fake one, in the tests
    """

    def __init__(self, api_key, model, effort="low", max_tokens=2000, client=None):
        self.api_key = api_key
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self._client = client

    def _get_client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError as error:
                raise AiError("library", str(error)) from error
            self._client = anthropic.Anthropic(
                api_key=self.api_key, timeout=TIMEOUT, max_retries=RETRIES
            )
        return self._client

    def check(self):
        """The key works and can use the model. It is free: it uses no tokens."""
        try:
            self._get_client().models.retrieve(self.model)
        except Exception as error:
            raise self._read_error(error) from error

    def ask(self, system, tools, messages, only_text=False, seconds=None):
        """One request.

        :param only_text: no more tools: it has to answer with what it knows
        :param seconds: what can be waited for, with the second try of the SDK
        :return: ``(message of the API, Call)``
        """
        params = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "tools": tools,
            "messages": messages,
            "output_config": {"effort": self.effort},
        }
        if only_text:
            params["tool_choice"] = {"type": "none"}
        if seconds:
            params["timeout"] = min(TIMEOUT, seconds / (RETRIES + 1))
        started = time.monotonic()
        try:
            message = self._get_client().messages.create(**params)
        except Exception as error:
            raise self._read_error(error) from error
        usage = message.usage
        call = Call(
            model=self.model,
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            cache_write=getattr(usage, "cache_creation_input_tokens", 0) or 0,
            cache_read=getattr(usage, "cache_read_input_tokens", 0) or 0,
            seconds=round(time.monotonic() - started, 2),
        )
        return message, call

    @staticmethod
    def _read_error(error):
        if isinstance(error, AiError):
            return error
        detail = str(getattr(error, "message", "") or error)
        status = getattr(error, "status_code", 0) or 0
        if status:
            kind = getattr(error, "type", "") or ""
            return AiError(_status_code(status, kind, detail), detail)
        # The errors of the SDK without an answer of the API: no network, or too late.
        name = type(error).__name__
        if name in ("APITimeoutError", "APIConnectionError"):
            return AiError("connection", detail)
        return AiError("unexpected", f"{name}: {detail}")
