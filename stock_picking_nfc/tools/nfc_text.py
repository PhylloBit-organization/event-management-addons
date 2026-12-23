# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Text of NFC tags: cleaning, chip serial numbers and name matching.

Pure Python on purpose (no Odoo import), so that it is tested without Odoo.
"""

import re
import unicodedata

MAX_TEXT = 200

# Invisible characters that some apps write on tags: zero-width marks (U+200B to
# U+200F), line and paragraph separators (U+2028, U+2029) and the byte order
# mark (U+FEFF). Built from their codes so that the source shows no invisible
# character.
_INVISIBLE = "".join(map(chr, [*range(0x200B, 0x2010), 0x2028, 0x2029, 0xFEFF]))
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f" + _INVISIBLE + "]")
_SPACES = re.compile(r"\s+")
_BRACKET_CODE = re.compile(r"^\[([^\[\]]+)\]\s*(.*)$")
_NOT_HEX = re.compile(r"[^0-9A-Fa-f]")
# Letters that Spanish (and Catalan, French or Portuguese) may write with a
# mark: in the SQL pattern they become "_" so that «TOBOGAN» finds «Tobogán».
_MARKED = frozenset("aceinouy")


def clean_text(text):
    """The text of a tag as a person reads it: no control characters, single spaces."""
    if not text:
        return ""
    text = unicodedata.normalize("NFC", str(text))
    text = _CONTROL.sub("", text)
    return _SPACES.sub(" ", text).strip()[:MAX_TEXT]


def clean_serial(serial):
    """Serial number of the chip as «04:B1:B0:72:3E:12:90».

    Chrome gives it with colons and other readers with dashes or nothing.
    """
    digits = _NOT_HEX.sub("", serial or "").upper()
    if len(digits) % 2:
        digits = "0" + digits
    return ":".join(digits[index : index + 2] for index in range(0, len(digits), 2))


def split_code(text):
    """Reference and name of a text written as Odoo shows products.

    «[HIN-001] Castillo hinchable» gives ("HIN-001", "Castillo hinchable");
    a text without brackets gives ("", text).
    """
    match = _BRACKET_CODE.match(text or "")
    if not match:
        return "", text or ""
    return match.group(1).strip(), match.group(2).strip()


def name_key(text):
    """Key to compare names: no accents, no case, single spaces."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(char for char in text if not unicodedata.combining(char))
    return _SPACES.sub(" ", text.casefold()).strip()


def like_escape(text):
    """Text to use literally in a LIKE pattern."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def name_pattern(text):
    """ILIKE pattern that finds every name equal to text once accents are removed.

    Each letter that may carry a mark becomes «_» and each run of spaces «%»;
    the candidates are then compared with name_key(), so the pattern only has
    to keep the search small.
    """
    parts = []
    for char in clean_text(text).lower():
        if char.isspace():
            if parts and parts[-1] != "%":
                parts.append("%")
            continue
        base = unicodedata.normalize("NFKD", char)[:1]
        parts.append("_" if base in _MARKED else like_escape(char))
    return "".join(parts)
