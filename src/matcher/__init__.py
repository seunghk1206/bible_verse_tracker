"""Text-to-bible-verse matching.

Given a free-form string (typically from live speech transcription), resolve
it to a bible verse:

- Reference-like input ("Genesis 1 1", "Genesis 1, 1", "gen 1:1",
  "first john chapter four verse seven") resolves via reference parsing.
- Quote-like input ("In the beginning God created the heavens and the
  earth") resolves via fuzzy full-text search over the selected translation.
- Anything else returns ``None``.
"""

from .data import available_versions, load_bible
from .matcher import BibleMatcher, MatchResult
from .reference import find_reference, parse_reference

__all__ = [
    "BibleMatcher",
    "MatchResult",
    "parse_reference",
    "find_reference",
    "available_versions",
    "load_bible",
]
