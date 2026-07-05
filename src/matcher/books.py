"""Canonical bible book names and the aliases they may be spoken/typed as."""

from __future__ import annotations

import re

# (canonical name, [aliases]) — aliases are matched after normalization
# (lowercased, punctuation stripped), so "1 Cor." and "1 cor" both hit "1 cor".
# Ordinal-prefixed books ("1 John") additionally get spoken variants
# ("first john", "one john", "i john") generated below.
_BOOKS: list[tuple[str, list[str]]] = [
    ("Genesis", ["gen", "ge", "gn"]),
    ("Exodus", ["exo", "ex", "exod"]),
    ("Leviticus", ["lev", "le", "lv"]),
    ("Numbers", ["num", "nu", "nm", "nb"]),
    ("Deuteronomy", ["deut", "dt", "deu"]),
    ("Joshua", ["josh", "jos", "jsh"]),
    ("Judges", ["judg", "jdg", "jg", "jdgs"]),
    ("Ruth", ["rth", "ru"]),
    ("1 Samuel", ["1 sam", "1 sa", "1 sm"]),
    ("2 Samuel", ["2 sam", "2 sa", "2 sm"]),
    ("1 Kings", ["1 kgs", "1 ki", "1 kin"]),
    ("2 Kings", ["2 kgs", "2 ki", "2 kin"]),
    ("1 Chronicles", ["1 chron", "1 chr", "1 ch"]),
    ("2 Chronicles", ["2 chron", "2 chr", "2 ch"]),
    ("Ezra", ["ezr", "ez"]),
    ("Nehemiah", ["neh", "ne"]),
    ("Esther", ["esth", "est", "es"]),
    ("Job", ["jb"]),
    ("Psalms", ["psalm", "ps", "psa", "psm", "pss", "psalter"]),
    ("Proverbs", ["prov", "pro", "prv", "pr", "proverb"]),
    ("Ecclesiastes", ["eccles", "eccl", "ecc", "ec", "qoheleth"]),
    (
        "Song of Solomon",
        ["song of songs", "song", "sos", "so", "canticles", "cant", "songs"],
    ),
    ("Isaiah", ["isa", "is"]),
    ("Jeremiah", ["jer", "je", "jr"]),
    ("Lamentations", ["lam", "la", "lamentation"]),
    ("Ezekiel", ["ezek", "eze", "ezk"]),
    ("Daniel", ["dan", "da", "dn"]),
    ("Hosea", ["hos", "ho"]),
    ("Joel", ["jl", "joe"]),
    ("Amos", ["am", "amo"]),
    ("Obadiah", ["obad", "ob", "oba"]),
    ("Jonah", ["jnh", "jon"]),
    ("Micah", ["mic", "mc"]),
    ("Nahum", ["nah", "na"]),
    ("Habakkuk", ["hab", "hb"]),
    ("Zephaniah", ["zeph", "zep", "zp"]),
    ("Haggai", ["hag", "hg"]),
    ("Zechariah", ["zech", "zec", "zc"]),
    ("Malachi", ["mal", "ml"]),
    ("Matthew", ["matt", "mat", "mt"]),
    ("Mark", ["mrk", "mk", "mr"]),
    ("Luke", ["luk", "lk"]),
    ("John", ["jn", "jhn", "joh"]),
    ("Acts", ["act", "ac", "acts of the apostles"]),
    ("Romans", ["rom", "ro", "rm"]),
    ("1 Corinthians", ["1 cor", "1 co"]),
    ("2 Corinthians", ["2 cor", "2 co"]),
    ("Galatians", ["gal", "ga"]),
    ("Ephesians", ["eph", "ephes"]),
    ("Philippians", ["phil", "php", "pp"]),
    ("Colossians", ["col", "co"]),
    ("1 Thessalonians", ["1 thess", "1 thes", "1 th"]),
    ("2 Thessalonians", ["2 thess", "2 thes", "2 th"]),
    ("1 Timothy", ["1 tim", "1 ti"]),
    ("2 Timothy", ["2 tim", "2 ti"]),
    ("Titus", ["tit", "ti"]),
    ("Philemon", ["philem", "phm", "pm"]),
    ("Hebrews", ["heb", "hebrew"]),
    ("James", ["jas", "jm"]),
    ("1 Peter", ["1 pet", "1 pe", "1 pt"]),
    ("2 Peter", ["2 pet", "2 pe", "2 pt"]),
    ("1 John", ["1 jn", "1 jhn", "1 joh"]),
    ("2 John", ["2 jn", "2 jhn", "2 joh"]),
    ("3 John", ["3 jn", "3 jhn", "3 joh"]),
    ("Jude", ["jud", "jd"]),
    ("Revelation", ["rev", "re", "revelations", "apocalypse", "revelation of john"]),
]

BOOK_NAMES: list[str] = [name for name, _ in _BOOKS]

# canonical name -> (Korean name, [Korean abbreviations]) — standard 개역 names
# and the conventional Korean abbreviation set (창, 출, ... 계).
_KOREAN_BOOKS: dict[str, tuple[str, list[str]]] = {
    "Genesis": ("창세기", ["창"]),
    "Exodus": ("출애굽기", ["출"]),
    "Leviticus": ("레위기", ["레"]),
    "Numbers": ("민수기", ["민"]),
    "Deuteronomy": ("신명기", ["신"]),
    "Joshua": ("여호수아", ["수"]),
    "Judges": ("사사기", ["삿"]),
    "Ruth": ("룻기", ["룻"]),
    "1 Samuel": ("사무엘상", ["삼상"]),
    "2 Samuel": ("사무엘하", ["삼하"]),
    "1 Kings": ("열왕기상", ["왕상"]),
    "2 Kings": ("열왕기하", ["왕하"]),
    "1 Chronicles": ("역대상", ["대상"]),
    "2 Chronicles": ("역대하", ["대하"]),
    "Ezra": ("에스라", ["스"]),
    "Nehemiah": ("느헤미야", ["느"]),
    "Esther": ("에스더", ["에"]),
    "Job": ("욥기", ["욥"]),
    "Psalms": ("시편", ["시"]),
    "Proverbs": ("잠언", ["잠"]),
    "Ecclesiastes": ("전도서", ["전"]),
    "Song of Solomon": ("아가", ["아"]),
    "Isaiah": ("이사야", ["사"]),
    "Jeremiah": ("예레미야", ["렘"]),
    "Lamentations": ("예레미야애가", ["애", "애가"]),
    "Ezekiel": ("에스겔", ["겔"]),
    "Daniel": ("다니엘", ["단"]),
    "Hosea": ("호세아", ["호"]),
    "Joel": ("요엘", ["욜"]),
    "Amos": ("아모스", ["암"]),
    "Obadiah": ("오바댜", ["옵"]),
    "Jonah": ("요나", ["욘"]),
    "Micah": ("미가", ["미"]),
    "Nahum": ("나훔", ["나"]),
    "Habakkuk": ("하박국", ["합"]),
    "Zephaniah": ("스바냐", ["습"]),
    "Haggai": ("학개", ["학"]),
    "Zechariah": ("스가랴", ["슥"]),
    "Malachi": ("말라기", ["말"]),
    "Matthew": ("마태복음", ["마", "마태"]),
    "Mark": ("마가복음", ["막", "마가"]),
    "Luke": ("누가복음", ["눅", "누가"]),
    "John": ("요한복음", ["요"]),
    "Acts": ("사도행전", ["행"]),
    "Romans": ("로마서", ["롬"]),
    "1 Corinthians": ("고린도전서", ["고전"]),
    "2 Corinthians": ("고린도후서", ["고후"]),
    "Galatians": ("갈라디아서", ["갈"]),
    "Ephesians": ("에베소서", ["엡"]),
    "Philippians": ("빌립보서", ["빌"]),
    "Colossians": ("골로새서", ["골"]),
    "1 Thessalonians": ("데살로니가전서", ["살전"]),
    "2 Thessalonians": ("데살로니가후서", ["살후"]),
    "1 Timothy": ("디모데전서", ["딤전"]),
    "2 Timothy": ("디모데후서", ["딤후"]),
    "Titus": ("디도서", ["딛"]),
    "Philemon": ("빌레몬서", ["몬"]),
    "Hebrews": ("히브리서", ["히"]),
    "James": ("야고보서", ["약"]),
    "1 Peter": ("베드로전서", ["벧전"]),
    "2 Peter": ("베드로후서", ["벧후"]),
    "1 John": ("요한일서", ["요일"]),
    "2 John": ("요한이서", ["요이"]),
    "3 John": ("요한삼서", ["요삼"]),
    "Jude": ("유다서", ["유"]),
    "Revelation": ("요한계시록", ["계", "계시록"]),
}

# canonical -> localized display name, per language
BOOK_DISPLAY: dict[str, dict[str, str]] = {
    "en": {name: name for name in BOOK_NAMES},
    "ko": {canon: ko for canon, (ko, _) in _KOREAN_BOOKS.items()},
}


def display_book(canonical: str, lang: str) -> str:
    return BOOK_DISPLAY.get(lang, {}).get(canonical, canonical)

_ORDINAL_VARIANTS = {
    "1": ["1", "1st", "first", "one", "i"],
    "2": ["2", "2nd", "second", "two", "ii"],
    "3": ["3", "3rd", "third", "three", "iii"],
}


def _normalize(s: str) -> str:
    s = re.sub(r"[^a-z0-9가-힣\s]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def _alias_forms(alias: str) -> list[str]:
    """Expand ordinal-prefixed aliases into every spoken/written variant."""
    m = re.match(r"^([123]) (.+)$", alias)
    if not m:
        return [alias]
    num, rest = m.groups()
    return [f"{prefix} {rest}" for prefix in _ORDINAL_VARIANTS[num]]


def _build_alias_map() -> dict[str, str]:
    amap: dict[str, str] = {}
    for name, aliases in _BOOKS:
        for raw in [name.lower()] + aliases:
            for form in _alias_forms(raw):
                amap[_normalize(form)] = name
    for canon, (ko_name, ko_aliases) in _KOREAN_BOOKS.items():
        for raw in [ko_name] + ko_aliases:
            amap[_normalize(raw)] = canon
    return amap


ALIAS_TO_BOOK: dict[str, str] = _build_alias_map()

# Longest alias is "acts of the apostles" (4 words)
MAX_ALIAS_WORDS = max(len(a.split()) for a in ALIAS_TO_BOOK)


def canonical_book(candidate: str) -> str | None:
    """Return the canonical book name for a candidate string, or None."""
    return ALIAS_TO_BOOK.get(_normalize(candidate))
