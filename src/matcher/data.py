"""Bible translation data: registry, loading, and on-demand download.

Data files follow the scrollmapper/bible_databases JSON schema:

    {"translation": "...", "books": [
        {"name": "Genesis", "chapters": [
            {"chapter": 1, "verses": [{"verse": 1, "text": "..."}]}]}]}
"""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .books import canonical_book

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"

_SOURCE_URL = (
    "https://raw.githubusercontent.com/scrollmapper/bible_databases/master/formats/json/{code}.json"
)

# code -> (human description, language) — all public domain
VERSIONS: dict[str, tuple[str, str]] = {
    "ASV": ("American Standard Version (1901)", "en"),
    "KJV": ("King James Version (1769)", "en"),
    "BSB": ("Berean Standard Bible (2022)", "en"),
    "BBE": ("Bible in Basic English (1949)", "en"),
    "YLT": ("Young's Literal Translation (1898)", "en"),
    "Darby": ("Darby Translation (1890)", "en"),
    "KorRV": ("개역한글 — Korean Revised Version (1961)", "ko"),
}

DEFAULT_VERSION = "ASV"
DEFAULT_VERSION_BY_LANG = {"en": "ASV", "ko": "KorRV"}
LANGUAGES = {"en": "English", "ko": "한국어 (Korean)"}


def version_language(code: str) -> str:
    return VERSIONS[code][1]


@dataclass
class Verse:
    book: str
    chapter: int
    verse: int
    text: str

    def display_ref(self) -> str:
        return f"{self.book} {self.chapter}:{self.verse}"


@dataclass
class Bible:
    version: str
    description: str
    lang: str = "en"
    # book name -> chapter number -> verse number -> text
    books: dict[str, dict[int, dict[int, str]]] = field(default_factory=dict)
    verses: list[Verse] = field(default_factory=list)

    def lookup(self, book: str, chapter: int, verse: int) -> Verse | None:
        text = self.books.get(book, {}).get(chapter, {}).get(verse)
        if text is None:
            return None
        return Verse(book, chapter, verse, text)

    def chapter_verse_count(self, book: str, chapter: int) -> int:
        return len(self.books.get(book, {}).get(chapter, {}))


def normalize_version(version: str) -> str | None:
    """Resolve a version code case-insensitively ('kjv' -> 'KJV')."""
    for code in VERSIONS:
        if code.lower() == version.lower():
            return code
    return None


def available_versions() -> dict[str, dict]:
    return {
        code: {"description": desc, "lang": lang}
        for code, (desc, lang) in VERSIONS.items()
    }


def _ensure_data_file(code: str) -> Path:
    path = DATA_DIR / f"{code}.json"
    if not path.exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        url = _SOURCE_URL.format(code=code)
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(url, tmp)
        tmp.rename(path)
    return path


_cache: dict[str, Bible] = {}


def load_bible(version: str) -> Bible:
    """Load (and cache) a translation. Raises ValueError for unknown codes."""
    code = normalize_version(version)
    if code is None:
        raise ValueError(
            f"Unknown bible version {version!r}. Available: {', '.join(VERSIONS)}"
        )
    if code in _cache:
        return _cache[code]

    raw = json.loads(_ensure_data_file(code).read_text(encoding="utf-8"))
    desc, lang = VERSIONS[code]
    bible = Bible(version=code, description=desc, lang=lang)
    for book in raw["books"]:
        # dataset book names use Roman numerals ("I Samuel"); canonicalize
        # to our "1 Samuel" style so lookups and references line up
        name = canonical_book(book["name"]) or book["name"]
        chapters: dict[int, dict[int, str]] = {}
        for ch in book["chapters"]:
            verses: dict[int, str] = {}
            for v in ch["verses"]:
                text = " ".join(v["text"].split())  # collapse stray whitespace
                if not text:
                    continue
                verses[v["verse"]] = text
                bible.verses.append(Verse(name, ch["chapter"], v["verse"], text))
            chapters[ch["chapter"]] = verses
        bible.books[name] = chapters

    _cache[code] = bible
    return bible
