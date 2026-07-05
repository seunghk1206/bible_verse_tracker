"""Tests for the whisper hallucination filter."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.stt.textfilter import clean_transcript


def test_korean_youtube_hallucinations_dropped():
    assert clean_transcript("다음 영상에서 만나요.") == ""
    assert clean_transcript("구독과 좋아요 부탁드립니다") == ""
    assert clean_transcript("시청해주셔서 감사합니다.") == ""


def test_english_hallucinations_dropped():
    assert clean_transcript("Thanks for watching!") == ""
    assert clean_transcript("Please subscribe to my channel") == ""
    assert clean_transcript("Subtitles by the Amara.org community") == ""


def test_repetition_loop_dropped():
    # the exact artifact observed live
    assert clean_transcript(
        "오늘의 주인공은? 네. 오늘의 주인공은? 네. 오늘의 주인공은? 네. "
        "오늘의 주인공은? 네. 오늘의 주인공은? 네."
    ) == ""
    assert clean_transcript("So. So. So. So. So. So.") == ""


def test_bracketed_tags_stripped():
    assert clean_transcript("[음악] 태초에 하나님이 천지를 창조하시니라") == "태초에 하나님이 천지를 창조하시니라"
    assert clean_transcript("[MUSIC PLAYING]") == ""


def test_real_speech_passes():
    for s in (
        "태초에 하나님이 천지를 창조하시니라",
        "창세기 1장 1절 말씀입니다",
        "in the beginning God created the heavens and the earth",
        "turn with me to psalm twenty three",
    ):
        assert clean_transcript(s) == s, s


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
