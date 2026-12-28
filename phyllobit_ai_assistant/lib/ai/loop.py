# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""The conversation with the AI: it asks for tools until it can answer."""

import time
from dataclasses import dataclass, field

from ..cards import told
from .client import AiError

MAX_ROUNDS = 10
# How many times an answer that is not right is given back.
MAX_REVIEWS = 2
# From here on it has to answer with what it has…
MAX_SECONDS = 45
# …and this is all that the user waits: the proxies in front of Odoo cut at 100 or 120.
DEADLINE = 75
LEAST_SECONDS = 12


@dataclass
class Result:
    """What a tool gives back.

    :param content: what the AI reads
    :param act: what the browser has to do; it ends the conversation
    :param cards: figures or records, for the user
    """

    content: str = ""
    is_error: bool = False
    act: dict | None = None
    cards: list = field(default_factory=list)


@dataclass
class Answer:
    """What comes out of a question."""

    text: str = ""
    act: dict | None = None
    cards: list = field(default_factory=list)
    # What the user can ask or order next, to press it
    following: list = field(default_factory=list)
    # The names of the tools used and everything that they have said
    tools: list = field(default_factory=list)
    said: list = field(default_factory=list)
    calls: list = field(default_factory=list)


def _text_of(message):
    texts = [block.text for block in message.content if block.type == "text"]
    return "\n".join(text.strip() for text in texts if text.strip())


def _run(toolbox, block):
    values = block.input if isinstance(block.input, dict) else {}
    return toolbox.run(block.name, values)


def _write_down(answer, name, result):
    """Keep what a tool has given, with the numbers of its cards."""
    answer.tools.append(name)
    if result.cards:
        first = len(answer.cards) + 1
        answer.cards += result.cards
        result.content = told(result.content, first, len(answer.cards))
    answer.said.append(result.content)


def converse(client, system, tools, messages, toolbox, answer=None, review=None):
    """Ask, run the tools that it wants and ask again, until there is an answer.

    :param toolbox: its ``run(name, values)`` gives a ``Result`` and never fails
    :param Answer answer: where everything is written down, also when it fails
    :param review: ``review(answer)`` says what is wrong with the text, for the AI to
        write it again, twice at most; nothing when it is right
    :raise AiError: when there is no answer
    """
    answer = answer or Answer()
    messages = list(messages)
    started = time.monotonic()
    reviews = 0
    for number in range(1, MAX_ROUNDS + 1):
        spent = time.monotonic() - started
        is_last = number == MAX_ROUNDS
        message, call = client.ask(
            system,
            tools,
            messages,
            only_text=is_last or spent > MAX_SECONDS,
            seconds=max(LEAST_SECONDS, DEADLINE - spent),
        )
        answer.calls.append(call)
        answer.text = _text_of(message)
        if message.stop_reason == "refusal":
            raise AiError("refusal")
        if message.stop_reason != "tool_use":
            if not answer.text:
                raise AiError(
                    "too_long" if message.stop_reason == "max_tokens" else "empty"
                )
            is_enough = is_last or reviews == MAX_REVIEWS or spent > MAX_SECONDS
            problem = review(answer) if review and not is_enough else ""
            if not problem:
                return answer
            reviews += 1
            messages += [
                {"role": "assistant", "content": message.content},
                {"role": "user", "content": problem},
            ]
            continue
        results = []
        for block in message.content:
            if block.type != "tool_use":
                continue
            result = _run(toolbox, block)
            _write_down(answer, block.name, result)
            if result.act:
                answer.act = result.act
                answer.text = str(block.input.get("say") or "").strip() or answer.text
                return answer
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result.content,
                    **({"is_error": True} if result.is_error else {}),
                }
            )
        messages += [
            {"role": "assistant", "content": message.content},
            {"role": "user", "content": results},
        ]
    raise AiError("empty")
