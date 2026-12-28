# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""The knowledge of the assistant: manuals in Markdown, split in short articles, and the
search of the ones that answer a question."""

import math
import re
import unicodedata

# What fits in an answer of the tool; a longer section is split in its subsections.
MAX_ARTICLE = 3500
MIN_ARTICLE = 80

HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*#*$", re.MULTILINE)
CODE_BLOCK = re.compile(r"^```.*?^```\s*$", re.MULTILINE | re.DOTALL)
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
# Without accents: they say nothing of what is asked.
STOP_WORDS = frozenset(
    [
        "a",
        "ahi",
        "al",
        "algo",
        "alli",
        "ante",
        "antes",
        "aqui",
        "asi",
        "aunque",
        "cada",
        "como",
        "con",
        "cual",
        "cuales",
        "cuando",
        "cuanta",
        "cuantas",
        "cuanto",
        "cuantos",
        "de",
        "debe",
        "deben",
        "debo",
        "del",
        "desde",
        "despues",
        "dice",
        "dicen",
        "donde",
        "el",
        "ella",
        "en",
        "entre",
        "es",
        "esa",
        "esas",
        "ese",
        "eso",
        "esos",
        "esta",
        "estan",
        "estas",
        "este",
        "esto",
        "estos",
        "estoy",
        "ha",
        "hace",
        "hacen",
        "hacer",
        "haces",
        "hacia",
        "haga",
        "hago",
        "han",
        "hasta",
        "hay",
        "haz",
        "he",
        "hemos",
        "la",
        "las",
        "le",
        "les",
        "lleva",
        "llevamos",
        "llevo",
        "lo",
        "los",
        "luego",
        "mas",
        "me",
        "mi",
        "mis",
        "mucha",
        "muchas",
        "mucho",
        "muchos",
        "muy",
        "necesita",
        "necesito",
        "no",
        "nos",
        "nuestra",
        "nuestras",
        "nuestro",
        "nuestros",
        "o",
        "otra",
        "otras",
        "otro",
        "otros",
        "para",
        "pasa",
        "pasar",
        "pero",
        "podemos",
        "pone",
        "ponen",
        "poner",
        "pongo",
        "por",
        "porque",
        "puede",
        "pueden",
        "puedes",
        "puedo",
        "que",
        "querria",
        "quien",
        "quienes",
        "quiere",
        "quieres",
        "quiero",
        "sale",
        "salen",
        "salir",
        "se",
        "ser",
        "si",
        "sin",
        "sino",
        "sirve",
        "sirven",
        "sobre",
        "son",
        "su",
        "sus",
        "tambien",
        "te",
        "tenemos",
        "tener",
        "tengo",
        "tiene",
        "tienen",
        "toda",
        "todas",
        "todo",
        "todos",
        "tu",
        "un",
        "una",
        "uno",
        "unos",
        "ve",
        "vemos",
        "veo",
        "ver",
        "y",
        "ya",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "did",
        "do",
        "does",
        "for",
        "from",
        "get",
        "had",
        "has",
        "have",
        "how",
        "i",
        "in",
        "is",
        "it",
        "my",
        "need",
        "of",
        "on",
        "or",
        "see",
        "that",
        "the",
        "this",
        "to",
        "want",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "you",
        "your",
    ]
)


def clean(text):
    """The text of an article without what the AI cannot use: drawings and pictures."""
    text = CODE_BLOCK.sub("", COMMENT.sub("", text))
    text = LINK.sub(r"\1", IMAGE.sub("", text))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _sections(text):
    """``[(level, title, body)]`` of a Markdown text."""
    # Headings inside a drawing are not headings.
    text = CODE_BLOCK.sub("", COMMENT.sub("", text.replace("\r\n", "\n")))
    marks = list(HEADING.finditer(text))
    result = []
    before = text[: marks[0].start()] if marks else text
    if before.strip():
        result.append((0, "", before))
    for mark, following in zip(marks, [*marks[1:], None], strict=True):
        body = text[mark.end() : following.start() if following else len(text)]
        result.append((len(mark[1]), LINK.sub(r"\1", mark[2]).strip(" *"), body))
    return result


def split(text, name=""):
    """The articles of a manual: one for each section, with the name of what it is in.

    :return: ``(title, [{"name", "body"}])``
    """
    title = name
    path = {}
    articles = []
    for level, heading, body in _sections(text):
        if level == 1 and title == name:
            title = heading
        path = {key: value for key, value in path.items() if key < level}
        if level > 1:
            path[level] = heading
        body = clean(body)
        if len(body) < MIN_ARTICLE:
            continue
        label = " › ".join(path[key] for key in sorted(path)) or title
        articles.extend(
            {"name": label, "body": part} for part in _parts(body, MAX_ARTICLE)
        )
    return title, articles


def _parts(body, size):
    """A text cut by its paragraphs in parts that are not longer than ``size``."""
    parts, current = [], ""
    for paragraph in body.split("\n\n"):
        if current and len(current) + len(paragraph) > size:
            parts.append(current)
            current = ""
        current = f"{current}\n\n{paragraph}".strip()
    return [*parts, current] if current else parts


def _all_words(text):
    """The words of a text, in small letters and without accents."""
    text = unicodedata.normalize("NFD", (text or "").lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.findall(r"[a-z0-9]+", text)


def key(title):
    """The same manual can have other signs in its title: «Manual 10 · Bills» and
    «Manual 10 - Bills» are one."""
    return "".join(_all_words(title))


def words(text):
    """The words that matter, without accents nor endings."""
    found = _all_words(text)
    return [_stem(word) for word in found if word not in STOP_WORDS and len(word) > 1]


def _stem(word):
    """«facturas», «facturar» and «facturación» are the same word here."""
    if len(word) > 5:
        word = re.sub(r"(aciones|acion|[ai]d[oa]s?|mente|ing|ed)$", "", word) or word
    if len(word) > 4:
        word = re.sub(r"(es|s)$", "", word)
    if len(word) > 3:
        word = re.sub(r"([aei]r|[aeio])$", "", word)
    return word


def pattern(word):
    """A word of :func:`words` for an ``ilike``: the text can have it with an accent,
    and any letter fits where one can go. The short ones stay: they would be any
    word."""
    return word if len(word) < 5 else re.sub(r"[aeioun]", "_", word)


def search(articles, question, limit=3, seen=None, total=0):
    """The articles that have the words of the question, the best ones first.

    :param articles: ``[{"name", "body", "keywords", "manual"}]``
    :param dict seen: in how many articles each word is, when these are only some
    :param total: how many articles there are in all
    """
    asked = set(words(question))
    if not asked or not articles:
        return []
    texts = [
        (
            words(f"{article['name']} {article.get('keywords') or ''}"),
            words(article["body"]),
        )
        for article in articles
    ]
    total = max(total, len(texts))
    here = {
        word: sum(word in title or word in body for title, body in texts)
        for word in asked
    }
    seen = {word: max(here[word], (seen or {}).get(word, 0)) for word in asked}
    average = sum(len(body) for _title, body in texts) / len(texts) or 1
    # An article does not repeat what its whole manual is about.
    manuals = {name: words(name) for name in {one.get("manual") for one in articles}}
    ranked = []
    for article, (title, body) in zip(articles, texts, strict=True):
        about = manuals[article.get("manual")]
        score = 0.0
        for word in asked:
            if not seen[word]:
                continue
            rare = math.log(1 + (total - seen[word] + 0.5) / (seen[word] + 0.5))
            times = body.count(word)
            long = 0.4 + 0.6 * len(body) / average
            score += rare * (
                times * 2.2 / (times + 1.2 * long)
                + 2.5 * (word in title)
                + 1.2 * (word in about)
            )
        if score:
            ranked.append((score, article))
    ranked.sort(key=lambda item: -item[0])
    best = ranked[0][0] if ranked else 0
    return [article for score, article in ranked[:limit] if score > best * 0.35]
