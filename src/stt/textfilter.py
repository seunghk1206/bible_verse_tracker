"""Filter whisper output for silence hallucinations.

On silent or near-silent audio, whisper models emit phrases memorized from
YouTube-subtitled training data ("다음 영상에서 만나요", "구독과 좋아요",
"Thanks for watching") and get stuck repeating a short phrase. These never
came from the speaker, so they are dropped before matching/display.
"""

from __future__ import annotations

import re

# Substring blacklist per language family. Matched case-insensitively on the
# normalized text; any hit drops the whole segment (a real sermon sentence
# containing one of these is vanishingly unlikely — and one lost window is
# harmless, the next window re-transcribes the same audio).
_HALLUCINATION_MARKERS = [
    # Korean YouTube/subtitle artifacts
    "다음 영상에서",
    "다음영상에서",
    "구독과 좋아요",
    "구독 부탁",
    "좋아요와 구독",
    "시청해 주셔서 감사",
    "시청해주셔서 감사",
    "시청 감사합니다",
    "영상 시청",
    "자막 제공",
    "자막 by",
    "한글자막",
    "mbc 뉴스",
    "kbs 뉴스",
    "ytn",
    # English equivalents
    "thanks for watching",
    "thank you for watching",
    "please subscribe",
    "like and subscribe",
    "see you in the next video",
    "subtitles by",
    "amara.org",
    "copyright ©",
    "www.",
]

_TAG_RE = re.compile(r"\[[^\]]*\]|\([^)]*\)|♪+|♫+")  # [music], (박수), ♪
_SENT_SPLIT = re.compile(r"(?<=[.?!。])\s+|(?<=[\?\!])")


def clean_transcript(text: str) -> str:
    """Return the cleaned segment text, or '' if it should be dropped."""
    if not text:
        return ""
    cleaned = _TAG_RE.sub(" ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return ""

    low = cleaned.lower()
    for marker in _HALLUCINATION_MARKERS:
        if marker in low:
            return ""

    # repetition loop: whisper stuck emitting the same phrase(s) over and over
    parts = [p.strip() for p in _SENT_SPLIT.split(cleaned) if p.strip()]
    if len(parts) >= 3:
        unique = {p.lower() for p in parts}
        factor = len(parts) / len(unique)
        if factor >= 3:
            return ""  # "오늘의 주인공은? 네." x5 — pure artifact
        if factor >= 2:
            # borderline looping; keep one pass of each phrase
            seen: list[str] = []
            for p in parts:
                if p.lower() not in {s.lower() for s in seen}:
                    seen.append(p)
            cleaned = " ".join(seen)

    return cleaned
