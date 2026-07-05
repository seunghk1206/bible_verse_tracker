"""Parse spoken/typed bible references.

Accepts the many shapes a reference shows up in live transcription:

    "Genesis 1 1"        "Genesis 1, 1"       "Genesis 1:1"
    "gen. 1.1"           "1 John 4:7"          "First John four seven"
    "Psalm 23"           "genesis chapter one verse one"

Returns a :class:`ParsedReference` or ``None``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .books import ALIAS_TO_BOOK, MAX_ALIAS_WORDS


@dataclass(frozen=True)
class ParsedReference:
    book: str
    chapter: int
    verse: int | None = None  # None -> whole-chapter reference
    verse_end: int | None = None  # set for ranges like "Genesis 1:1-3"

    def display(self) -> str:
        s = f"{self.book} {self.chapter}"
        if self.verse is not None:
            s += f":{self.verse}"
            if self.verse_end is not None and self.verse_end != self.verse:
                s += f"-{self.verse_end}"
        return s


_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}


def _words_to_numbers(tokens: list[str]) -> list[str]:
    """Collapse number words into digit tokens: 'one hundred nineteen' -> '119'.

    Merging stops where a new spoken number must begin, so "three sixteen"
    (John 3:16) yields ['3', '16'] rather than 19.
    """
    out: list[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in _UNITS or tok in _TENS or tok == "hundred":
            value, consumed = 0, 0
            has_tens = has_units = False
            while i + consumed < len(tokens):
                t = tokens[i + consumed]
                if t == "hundred":
                    value = (value or 1) * 100
                    has_tens = has_units = False
                elif t in _TENS:
                    if has_tens or has_units:
                        break
                    value += _TENS[t]
                    has_tens = True
                elif t in _UNITS:
                    if has_units or (has_tens and _UNITS[t] >= 10):
                        break
                    value += _UNITS[t]
                    has_units = True
                else:
                    break
                consumed += 1
            out.append(str(value))
            i += consumed
        else:
            out.append(tok)
            i += 1
    return out


# sino-Korean numerals: 십육 -> 16, 이십삼 -> 23, 백십구 -> 119
_SINO_DIGITS = {"일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9}
_SINO_RE = re.compile(r"^[일이삼사오육칠팔구십백]+$")


def _sino_korean_to_int(word: str) -> int | None:
    total, current = 0, 0
    for ch in word:
        if ch == "백":
            total += (current or 1) * 100
            current = 0
        elif ch == "십":
            total += (current or 1) * 10
            current = 0
        elif ch in _SINO_DIGITS:
            current = _SINO_DIGITS[ch]
        else:
            return None
    return total + current


def _normalize_korean(text: str) -> str:
    """Turn Korean reference syntax into plain numbers.

    "창세기 1장 1절" -> "창세기 1 1"; "요한복음 삼장 십육절" -> "요한복음 3 16".
    Sino-Korean numerals convert only when attached to 장/절/편 — a bare 이/사
    inside a quotation is a normal word, not a number.
    """
    def _num(m: re.Match) -> str:
        word = m.group(1)
        n = _sino_korean_to_int(word) if not word.isdigit() else int(word)
        return f" {n} " if n is not None else m.group(0)

    text = re.sub(r"(\d+|[일이삼사오육칠팔구십백]+)\s*(?:장|절|편)", _num, text)
    return re.sub(r"(^|\s)제(?=\d|\s)", " ", text)  # ordinal prefix 제1장 etc.


def _normalize_tokens(text: str) -> list[str]:
    text = _normalize_korean(text.lower())
    # keep hyphens between digits (verse ranges), turn all else into spaces
    text = re.sub(r"(?<=\d)-(?=\d)", "–", text)
    text = re.sub(r"[^a-z0-9가-힣–\s]", " ", text)
    text = text.replace("–", "-")
    tokens = text.split()
    tokens = _words_to_numbers(tokens)
    # standalone multi-char sino-Korean numerals ("십육") are unambiguous
    tokens = [
        str(_sino_korean_to_int(t)) if len(t) > 1 and _SINO_RE.match(t) else t
        for t in tokens
    ]
    # drop filler words that show up in spoken references ("of"/"the" are kept:
    # they appear inside real book names like Song of Solomon)
    tokens = [t for t in tokens if t not in ("chapter", "verse", "verses", "vs", "v")]
    # strip a leading "the book of" / "book of" / "the"
    while tokens and tokens[0] in ("the", "book", "of"):
        tokens.pop(0)
    return tokens


_RANGE_RE = re.compile(r"^(\d+)-(\d+)$")


def _book_at(tokens: list[str], i: int) -> tuple[str, int] | None:
    """Longest book alias starting at token ``i`` -> (book, tokens consumed)."""
    for n in range(min(MAX_ALIAS_WORDS, len(tokens) - i), 0, -1):
        candidate = " ".join(tokens[i : i + n])
        if candidate in ALIAS_TO_BOOK:
            return ALIAS_TO_BOOK[candidate], n
    return None


def _numbers_after(tokens: list[str], start: int) -> tuple[ParsedReference | None, int]:
    """Build a reference from book + the numeric tokens at ``start``.

    Returns (reference, tokens consumed by numbers). The book is patched in
    by the caller; here `book` is a placeholder in the returned dataclass.
    """
    nums = tokens[start : start + 2]
    if not nums or not nums[0].isdigit():
        return None, 0
    chapter = int(nums[0])
    if chapter <= 0:
        return None, 0
    if len(nums) == 1 or (not nums[1].isdigit() and not _RANGE_RE.match(nums[1])):
        return ParsedReference("", chapter), 1

    m = _RANGE_RE.match(nums[1])
    if m:
        v1, v2 = int(m.group(1)), int(m.group(2))
        if v1 <= 0 or v2 < v1:
            return ParsedReference("", chapter), 1
        return ParsedReference("", chapter, v1, v2), 2

    verse = int(nums[1])
    if verse <= 0:
        return ParsedReference("", chapter), 1
    return ParsedReference("", chapter, verse), 2


def parse_reference(text: str) -> ParsedReference | None:
    """Parse ``text`` as a bible reference, or return None.

    The whole string must be a reference (plus harmless filler); a verse
    quotation that merely *mentions* numbers will not parse.
    """
    if not text or len(text) > 80:
        return None
    tokens = _normalize_tokens(text)
    if len(tokens) < 2:
        return None

    hit = _book_at(tokens, 0)
    if hit is None:
        return None
    book, consumed = hit
    ref, n_nums = _numbers_after(tokens, consumed)
    if ref is None or consumed + n_nums != len(tokens):
        return None  # trailing tokens -> not a pure reference
    return ParsedReference(book, ref.chapter, ref.verse, ref.verse_end)


def find_reference(text: str) -> ParsedReference | None:
    """Find a reference *embedded* in speech, e.g. "turn with me to psalm
    twenty three" or "let us remember john chapter 3 verse 16".

    Requires a book name immediately followed by a number, so a bare mention
    ("john said unto them") does not trigger. Returns the last reference in
    the string (the most recently spoken one).
    """
    if not text or len(text) > 400:
        return None
    tokens = _normalize_tokens(text)
    found: ParsedReference | None = None
    i = 0
    # forward scan so "1 john 4 7" binds as 1 John before bare "john" could
    while i < len(tokens) - 1:
        hit = _book_at(tokens, i)
        if hit is None:
            i += 1
            continue
        book, consumed = hit
        ref, n_nums = _numbers_after(tokens, i + consumed)
        if ref is not None and n_nums > 0:
            found = ParsedReference(book, ref.chapter, ref.verse, ref.verse_end)
            i += consumed + n_nums
        else:
            i += 1
    return found
