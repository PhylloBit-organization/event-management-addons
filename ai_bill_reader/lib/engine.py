"""The engines that read a PDF. Odoo only knows ``Engine.read``.

v1 reads with the customer's own Anthropic key (``ClaudeEngine``). A later
engine (our own credits, a proxy) only has to implement ``read``.
"""

import base64
import json
import time
from dataclasses import asdict, dataclass

from . import pricing
from .schema import SCHEMA, SYSTEM_PROMPT, user_text

# Room for the thinking and for invoices of some hundred lines.
MAX_TOKENS = 32000
EFFORTS = ("low", "medium", "high")


class ReaderError(Exception):
    """The PDF could not be read. ``retryable``: it may work later.

    ``call`` is set when the API answered (and charged) but the answer is
    not usable.
    """

    def __init__(self, code, detail="", retryable=False, call=None):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail
        self.retryable = retryable
        self.call = call


@dataclass
class Call:
    """One request to the API, for the usage log."""

    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write: int = 0
    cache_read: int = 0
    seconds: float = 0.0
    request_id: str = ""
    stop_reason: str = ""

    @property
    def cost(self):
        return pricing.cost(
            self.model,
            self.input_tokens,
            self.output_tokens,
            self.cache_write,
            self.cache_read,
        )

    def to_dict(self):
        return dict(asdict(self), cost=self.cost)


class Engine:
    """Reads one PDF; returns ``(raw JSON as dict, Call)``."""

    model = ""

    def check(self):
        """Raise ``ReaderError`` if the engine cannot read."""
        return True

    def read(self, pdf, company, hints=None, previous=None, problems=None):
        raise NotImplementedError


def _status_error(error):
    status = getattr(error, "status_code", 0) or 0
    detail = getattr(error, "message", "") or str(error)
    kind = getattr(error, "type", "") or ""
    if status == 401 or kind == "authentication_error":
        return ReaderError("auth", detail)
    if status == 402 or kind == "billing_error" or "credit balance" in detail.lower():
        return ReaderError("credit", detail)
    if status == 403:
        return ReaderError("permission", detail)
    if status == 404:
        return ReaderError("model", detail)
    if status == 413:
        return ReaderError("too_large", detail)
    if status == 429:
        return ReaderError("rate_limit", detail, retryable=True)
    if status >= 500:
        return ReaderError("server", detail, retryable=True)
    return ReaderError("bad_request", detail)


class ClaudeEngine(Engine):
    """Claude through the official ``anthropic`` SDK, with structured output."""

    def __init__(
        self,
        api_key,
        model=pricing.DEFAULT_MODEL,
        effort="low",
        timeout=240.0,
        max_retries=2,
        client=None,
        schema=SCHEMA,
        system_prompt=SYSTEM_PROMPT,
    ):
        self.api_key = api_key
        self.model = model
        self.effort = effort if effort in EFFORTS else "low"
        self.timeout = timeout
        self.max_retries = max_retries
        self._client = client
        # The invoice request; a bridge module may ask for more (delivery notes).
        self.schema = schema
        self.system_prompt = system_prompt

    def _get_client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError as error:
                raise ReaderError("sdk_missing", str(error)) from error
            self._client = anthropic.Anthropic(
                api_key=self.api_key,
                timeout=self.timeout,
                max_retries=self.max_retries,
            )
        return self._client

    def params(self, pdf, company, hints=None, previous=None, problems=None):
        """The request of an invoice: the PDF first, then what to do with it."""
        return self.request(
            pdf,
            self.system_prompt,
            user_text(company, hints, previous, problems),
            self.schema,
        )

    def request(self, pdf, system, text, schema, max_tokens=MAX_TOKENS):
        """Any document: the PDF, then ``text``; the answer follows ``schema``.

        ``system`` is cached, so it must not change between documents.
        """
        return {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": [
                {
                    "type": "text",
                    "text": system,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "document",
                            "source": {
                                "type": "base64",
                                "media_type": "application/pdf",
                                "data": base64.standard_b64encode(pdf).decode(),
                            },
                        },
                        {"type": "text", "text": text},
                    ],
                }
            ],
            "output_config": {
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": schema},
            },
        }

    def check(self):
        """The key works and can use the model (free: no tokens)."""
        try:
            self._get_client().models.retrieve(self.model)
        except Exception as error:  # noqa: BLE001 - mapped below
            raise self._map_error(error) from error
        return True

    def read(self, pdf, company, hints=None, previous=None, problems=None):
        return self.send(self.params(pdf, company, hints, previous, problems))

    def ask(self, pdf, system, text, schema, max_tokens=MAX_TOKENS):
        """Read any document with its own prompt and schema (certifications,
        budgets...): ``(answer as dict, Call)``."""
        return self.send(self.request(pdf, system, text, schema, max_tokens))

    def send(self, params):
        client = self._get_client()
        started = time.monotonic()
        try:
            with client.messages.stream(**params) as stream:
                message = stream.get_final_message()
                request_id = getattr(stream, "request_id", "") or ""
        except Exception as error:  # noqa: BLE001 - mapped below
            raise self._map_error(error) from error
        call = self._call(message, time.monotonic() - started)
        call.request_id = request_id
        if message.stop_reason == "refusal":
            raise ReaderError("refusal", call=call)
        if message.stop_reason == "schema_enforcement_failed":
            # The answer does not follow the schema; asking again can succeed.
            raise ReaderError("schema", retryable=True, call=call)
        if message.stop_reason == "max_tokens":
            raise ReaderError("max_tokens", call=call)
        text = next(
            (block.text for block in message.content if block.type == "text"), ""
        )
        try:
            data = json.loads(text)
        except ValueError as error:
            raise ReaderError("invalid_json", str(error), call=call) from error
        if not isinstance(data, dict):
            raise ReaderError("invalid_json", "not an object", call=call)
        return data, call

    def _call(self, message, seconds):
        usage = message.usage
        return Call(
            model=self.model,
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            cache_write=getattr(usage, "cache_creation_input_tokens", 0) or 0,
            cache_read=getattr(usage, "cache_read_input_tokens", 0) or 0,
            seconds=round(seconds, 2),
            stop_reason=message.stop_reason or "",
        )

    @staticmethod
    def _map_error(error):
        try:
            import anthropic
        except ImportError:  # a fake client in the tests
            anthropic = None
        if isinstance(error, ReaderError):
            return error
        if anthropic is not None:
            if isinstance(error, anthropic.APITimeoutError):
                return ReaderError("timeout", str(error), retryable=True)
            if isinstance(error, anthropic.APIConnectionError):
                return ReaderError("connection", str(error), retryable=True)
            if isinstance(error, anthropic.APIStatusError):
                return _status_error(error)
        if hasattr(error, "status_code"):
            return _status_error(error)
        return ReaderError("unexpected", f"{type(error).__name__}: {error}")
