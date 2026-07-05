"""Matcher tests. Run with: python -m pytest tests/ -q  (or python tests/test_matcher.py)"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.matcher import BibleMatcher, parse_reference


def _asv() -> BibleMatcher:
    global _ASV
    try:
        return _ASV
    except NameError:
        _ASV = BibleMatcher("ASV")
        return _ASV


# ---------------------------------------------------------- reference parsing

def test_parse_plain_spaces():
    r = parse_reference("Genesis 1 1")
    assert r and (r.book, r.chapter, r.verse) == ("Genesis", 1, 1)


def test_parse_comma():
    r = parse_reference("Genesis 1, 1")
    assert r and (r.book, r.chapter, r.verse) == ("Genesis", 1, 1)


def test_parse_colon_and_abbrev():
    r = parse_reference("gen. 1:1")
    assert r and (r.book, r.chapter, r.verse) == ("Genesis", 1, 1)


def test_parse_numbered_book_spoken():
    for s in ("1 John 4:7", "first john 4 7", "First John four seven", "one john 4, 7"):
        r = parse_reference(s)
        assert r and (r.book, r.chapter, r.verse) == ("1 John", 4, 7), s


def test_parse_spoken_words():
    r = parse_reference("genesis chapter one verse one")
    assert r and (r.book, r.chapter, r.verse) == ("Genesis", 1, 1)
    r = parse_reference("john three sixteen")
    assert r and (r.book, r.chapter, r.verse) == ("John", 3, 16)
    r = parse_reference("psalm one hundred nineteen verse eleven")
    assert r and (r.book, r.chapter, r.verse) == ("Psalms", 119, 11)


def test_parse_chapter_only():
    r = parse_reference("Psalm 23")
    assert r and (r.book, r.chapter, r.verse) == ("Psalms", 23, None)


def test_parse_range():
    r = parse_reference("Genesis 1:1-3")
    assert r and (r.chapter, r.verse, r.verse_end) == (1, 1, 3)


def test_parse_rejects_non_references():
    assert parse_reference("hello there everyone") is None
    assert parse_reference("the quick brown fox") is None
    assert parse_reference("") is None


# ---------------------------------------------------------------- matching

def test_reference_to_verse():
    m = _asv().match("Genesis 1 1")
    assert m and m.ref == "Genesis 1:1"
    assert m.text == "In the beginning God created the heavens and the earth."


def test_reference_with_comma_same_verse():
    a = _asv().match("Genesis 1 1")
    b = _asv().match("Genesis 1, 1")
    assert a and b and a.ref == b.ref and a.text == b.text


def test_quote_to_reference():
    m = _asv().match("In the beginning God created the heavens and the earth")
    assert m and m.book == "Genesis" and m.chapter == 1 and m.verse == 1
    assert m.kind == "quote"


def test_quote_with_transcription_noise():
    m = _asv().match(
        "you know in the beginning God created the heavens and the earth amen"
    )
    assert m and m.ref.startswith("Genesis 1:1")


def test_partial_quote():
    m = _asv().match("for God so loved the world that he gave his only begotten son")
    assert m and m.book == "John" and m.chapter == 3 and m.verse == 16


def test_short_famous_verse():
    m = BibleMatcher("KJV").match("Jesus wept")
    assert m is None or (m.book, m.chapter) == ("John", 11)  # too short to be confident


def test_no_match_returns_none():
    assert _asv().match("I had pizza for lunch and watched a movie") is None
    assert _asv().match("the server returned an error yesterday") is None
    assert _asv().match("okay") is None
    assert _asv().match("") is None


def test_common_word_speech_returns_none():
    assert _asv().match("now a word about our potluck next saturday") is None
    assert _asv().match("good morning everyone let us open our bibles") is None
    assert _asv().match("thank you all so much for being here with us") is None


def test_embedded_reference_in_speech():
    m = _asv().match("turn with me to psalm twenty three")
    assert m and m.book == "Psalms" and m.chapter == 23 and m.kind == "chapter"
    m = _asv().match("let us also remember John chapter three verse sixteen")
    assert m and m.ref == "John 3:16"
    m = _asv().match("please open your bibles to first corinthians thirteen four")
    assert m and m.ref == "1 Corinthians 13:4"
    m = _asv().match("looking at psalm 23 and then john 3 16 today")
    assert m and m.ref == "John 3:16"  # the last reference spoken wins


def test_embedded_numbered_book_not_shadowed():
    m = _asv().match("please turn to 1 john 4 7 with me")
    assert m and m.ref == "1 John 4:7"


def test_bare_book_mention_is_not_a_reference():
    assert _asv().match("as john said unto them all gathered") is None


def test_nonexistent_reference_returns_none():
    assert _asv().match("Genesis 99 1") is None
    assert _asv().match("Genesis 1 999") is None


def test_version_differences():
    asv = _asv().match("Genesis 1 1")
    kjv = BibleMatcher("KJV").match("Genesis 1 1")
    assert asv and "heavens" in asv.text
    assert kjv and "heaven and the earth" in kjv.text


def test_quote_matches_right_version():
    kjv = BibleMatcher("KJV").match("In the beginning God created the heaven and the earth")
    assert kjv and kjv.ref == "Genesis 1:1"


# ------------------------------------------------------------------ korean

def _kor() -> BibleMatcher:
    global _KOR
    try:
        return _KOR
    except NameError:
        _KOR = BibleMatcher("KorRV")
        return _KOR


def test_korean_reference_forms():
    for s in ("창세기 1장 1절", "창세기 1 1", "창 1:1", "창세기 1, 1"):
        m = _kor().match(s)
        assert m and m.book == "Genesis" and (m.chapter, m.verse) == (1, 1), s
        assert m.ref == "창세기 1:1"
    assert _kor().match("창세기 1장 1절").text == "태초에 하나님이 천지를 창조하시니라"


def test_korean_sino_numerals():
    m = _kor().match("요한복음 삼장 십육절")
    assert m and m.ref == "요한복음 3:16"
    m = _kor().match("시편 백십구편 십일절")
    assert m and m.book == "Psalms" and (m.chapter, m.verse) == (119, 11)


def test_korean_abbreviations():
    m = _kor().match("요삼 1장 2절")
    assert m and m.book == "3 John" and m.ref == "요한삼서 1:2"


def test_korean_chapter_only():
    m = _kor().match("시편 23편")
    assert m and m.kind == "chapter" and m.ref == "시편 23"


def test_korean_quote_to_reference():
    m = _kor().match("태초에 하나님이 천지를 창조하시니라")
    assert m and m.book == "Genesis" and (m.chapter, m.verse) == (1, 1)
    m = _kor().match("하나님이 세상을 이처럼 사랑하사 독생자를 주셨으니")
    assert m and m.book == "John" and (m.chapter, m.verse) == (3, 16)


def test_korean_embedded_reference():
    m = _kor().match("오늘은 요한복음 3장 16절 말씀을 보겠습니다")
    assert m and m.ref == "요한복음 3:16"


def test_korean_no_match_returns_none():
    assert _kor().match("오늘 점심은 김치찌개를 먹었습니다") is None
    assert _kor().match("주차장이 복잡하니 조심하세요") is None


def test_korean_quote_with_transcription_noise():
    # what whisper actually heard in testing: 태초의 (particle changed),
    # 하나늄 (typo) — bigram matching must still resolve these
    m = _kor().match("태초의 하나님이 천지를 창조하시니라")
    assert m and m.book == "Genesis" and (m.chapter, m.verse) == (1, 1)
    m = _kor().match("태초의 하나늄이 천지를 창조하시니라")
    assert m and m.book == "Genesis" and (m.chapter, m.verse) == (1, 1)


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"  ok    {name}")
            except AssertionError as e:
                failures += 1
                print(f"  FAIL  {name}: {e}")
    print("PASS" if failures == 0 else f"{failures} FAILURES")
    sys.exit(1 if failures else 0)
