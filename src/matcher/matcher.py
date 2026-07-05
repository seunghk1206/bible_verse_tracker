"""Match free-form text to bible verses.

Two strategies, tried in order:

1. Reference parsing — "Genesis 1 1", "Genesis 1, 1", "gen 1:1", "first
   john four seven" all resolve directly to a verse.
2. Quote search — fuzzy full-text match of the input against every verse in
   the selected translation, robust to the noise of live transcription
   (dropped words, filler, surrounding speech). Returns ``None`` when
   nothing clears the confidence threshold.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .books import display_book
from .data import Bible, load_bible
from .reference import ParsedReference, find_reference, parse_reference

# Tokens appearing in more than this fraction of verses are skipped during
# candidate generation (their IDF is negligible; their posting lists are huge).
_CANDIDATE_DF_CUTOFF = 0.25
_TOP_CANDIDATES = 30
_MIN_QUOTE_TOKENS = 4  # require at least this many in-vocabulary tokens
_SCORE_THRESHOLD = 0.62
_SHORT_INPUT_TOKENS = 6       # inputs shorter than this need a higher score...
_SHORT_SCORE_THRESHOLD = 0.75
# a quote match must share at least 2 "informative" words (appearing in fewer
# than ~1/30th of verses) with the verse — common-word overlap alone
# ("now a word about our...") is never enough
_MIN_INFORMATIVE_SHARED = 2


@dataclass
class MatchResult:
    version: str
    book: str  # canonical English name ("Genesis"), regardless of language
    chapter: int
    verse: int | None
    text: str
    score: float
    kind: str  # "reference" | "chapter" | "quote"
    verse_end: int | None = None
    book_display: str | None = None  # localized name ("창세기") when set

    def _fmt(self, book: str) -> str:
        s = f"{book} {self.chapter}"
        if self.verse is not None:
            s += f":{self.verse}"
            if self.verse_end is not None and self.verse_end != self.verse:
                s += f"-{self.verse_end}"
        return s

    @property
    def ref(self) -> str:
        return self._fmt(self.book_display or self.book)

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "book": self.book,
            "chapter": self.chapter,
            "verse": self.verse,
            "verse_end": self.verse_end,
            "ref": self._fmt(self.book),
            "ref_display": self.ref,
            "text": self.text,
            "score": round(self.score, 3),
            "kind": self.kind,
        }


def _tokenize(text: str, lang: str = "en") -> list[str]:
    """Split text into match units.

    English: word tokens. Korean: character bigrams within each hangul run —
    eojeol (space-separated words) are agglutinative, so a single particle
    change ("태초에" vs "태초의") would break whole-word matching; syllable
    bigrams stay stable under such variation.
    """
    words = re.findall(r"[a-z0-9가-힣']+", text.lower().replace("’", "'"))
    if lang != "ko":
        return words
    units: list[str] = []
    for w in words:
        for run in re.findall(r"[가-힣]+|[a-z0-9']+", w):
            if not re.match(r"[가-힣]", run) or len(run) == 1:
                units.append(run)
            else:
                units.extend(run[i : i + 2] for i in range(len(run) - 1))
    return units


@dataclass
class _Index:
    token_lists: list[list[str]] = field(default_factory=list)
    token_sets: list[set[str]] = field(default_factory=list)
    idf: dict[str, float] = field(default_factory=dict)
    verse_idf_sum: list[float] = field(default_factory=list)
    postings: dict[str, list[int]] = field(default_factory=dict)
    informative_idf: float = 0.0  # idf above which a token counts as informative


def _build_index(bible: Bible) -> _Index:
    idx = _Index()
    df: dict[str, int] = {}
    for v in bible.verses:
        tokens = _tokenize(v.text, bible.lang)
        idx.token_lists.append(tokens)
        tset = set(tokens)
        idx.token_sets.append(tset)
        for t in tset:
            df[t] = df.get(t, 0) + 1
    n = len(bible.verses)
    idx.idf = {t: math.log(n / c) for t, c in df.items()}
    idx.informative_idf = math.log(30.0)  # in fewer than ~1/30th of verses
    for i, tset in enumerate(idx.token_sets):
        idx.verse_idf_sum.append(sum(idx.idf[t] for t in tset))
        for t in tset:
            if df[t] <= n * _CANDIDATE_DF_CUTOFF:
                idx.postings.setdefault(t, []).append(i)
    return idx


class BibleMatcher:
    """Matches strings to verses of one bible translation."""

    def __init__(self, version: str):
        self.bible: Bible = load_bible(version)
        self.version = self.bible.version
        self.lang = self.bible.lang
        self._index = _build_index(self.bible)

    def _display(self, book: str) -> str:
        return display_book(book, self.lang)

    # ------------------------------------------------------------- public

    def match(self, text: str) -> MatchResult | None:
        """Resolve ``text`` to a verse (reference or quotation), else None."""
        if not text or not text.strip():
            return None
        ref = parse_reference(text)
        if ref is not None:
            resolved = self._resolve_reference(ref)
            if resolved is not None:
                return resolved
            # a parsed-but-nonexistent reference (e.g. "Genesis 99 1") is
            # still not a quote; fall through to quote search anyway, since
            # e.g. "judges us all" can false-parse as a reference attempt

        quote = self._match_quote(text)
        if quote is not None:
            return quote

        # reference embedded in speech: "turn with me to psalm twenty three"
        embedded = find_reference(text)
        if embedded is not None:
            return self._resolve_reference(embedded)
        return None

    def search(self, text: str, top_k: int = 5) -> list[MatchResult]:
        """Top quote-search candidates regardless of threshold (for UIs)."""
        return [r for r, _ in self._quote_candidates(text)[:top_k]]

    def lookup(self, book: str, chapter: int, verse: int) -> MatchResult | None:
        v = self.bible.lookup(book, chapter, verse)
        if v is None:
            return None
        return MatchResult(
            self.version, v.book, v.chapter, v.verse, v.text, 1.0, "reference",
            book_display=self._display(v.book),
        )

    # ------------------------------------------------------------ internal

    def _resolve_reference(self, ref: ParsedReference) -> MatchResult | None:
        if ref.verse is None:
            # chapter-only reference ("Psalm 23")
            count = self.bible.chapter_verse_count(ref.book, ref.chapter)
            if count == 0:
                return None
            first = self.bible.lookup(ref.book, ref.chapter, 1)
            return MatchResult(
                self.version, ref.book, ref.chapter, None,
                first.text if first else "", 1.0, "chapter",
                book_display=self._display(ref.book),
            )
        end = ref.verse_end if ref.verse_end is not None else ref.verse
        texts = []
        for n in range(ref.verse, end + 1):
            v = self.bible.lookup(ref.book, ref.chapter, n)
            if v is None:
                return None
            texts.append(v.text)
        return MatchResult(
            self.version, ref.book, ref.chapter, ref.verse,
            " ".join(texts), 1.0, "reference",
            verse_end=ref.verse_end,
            book_display=self._display(ref.book),
        )

    def _quote_candidates(self, text: str) -> list[tuple[MatchResult, float]]:
        idx = self._index
        in_tokens = [t for t in _tokenize(text, self.lang) if t in idx.idf]
        if len(in_tokens) < _MIN_QUOTE_TOKENS:
            return []
        in_set = set(in_tokens)
        in_idf_sum = sum(idx.idf[t] for t in in_set)
        if in_idf_sum <= 0:
            return []

        # candidate generation: accumulate shared IDF via posting lists
        acc: dict[int, float] = {}
        for t in in_set:
            w = idx.idf[t]
            for vi in idx.postings.get(t, ()):
                acc[vi] = acc.get(vi, 0.0) + w
        if not acc:
            return []
        candidates = sorted(acc, key=acc.get, reverse=True)[:_TOP_CANDIDATES]

        scored: list[tuple[MatchResult, float]] = []
        for vi in candidates:
            score = self._score_pair(in_tokens, in_set, in_idf_sum, vi)
            v = self.bible.verses[vi]
            scored.append(
                (
                    MatchResult(
                        self.version, v.book, v.chapter, v.verse,
                        v.text, score, "quote",
                        book_display=self._display(v.book),
                    ),
                    score,
                )
            )
        scored.sort(key=lambda p: p[1], reverse=True)
        return scored

    def _score_pair(
        self, in_tokens: list[str], in_set: set[str], in_idf_sum: float, vi: int
    ) -> float:
        idx = self._index
        vset = idx.token_sets[vi]
        shared = in_set & vset
        if not shared:
            return 0.0
        informative = sum(1 for t in shared if idx.idf[t] >= idx.informative_idf)
        if informative < _MIN_INFORMATIVE_SHARED:
            return 0.0
        shared_idf = sum(idx.idf[t] for t in shared)
        # containment: does the smaller side live inside the bigger one?
        containment = shared_idf / max(min(in_idf_sum, idx.verse_idf_sum[vi]), 1e-9)

        # ordered confirmation: contiguous, in-order token runs
        vtokens = idx.token_lists[vi]
        sm = SequenceMatcher(None, in_tokens, vtokens, autojunk=False)
        blocks = sm.get_matching_blocks()
        matched = sum(b.size for b in blocks)
        longest = max((b.size for b in blocks), default=0)
        ordered = matched / max(min(len(in_tokens), len(vtokens)), 1)

        min_len = min(len(in_tokens), len(vtokens))
        if longest < min(3, min_len):
            return 0.0
        return 0.5 * containment + 0.5 * ordered

    def _match_quote(self, text: str) -> MatchResult | None:
        scored = self._quote_candidates(text)
        if not scored:
            return None
        best, score = scored[0]
        n_tokens = len([t for t in _tokenize(text, self.lang) if t in self._index.idf])
        threshold = (
            _SHORT_SCORE_THRESHOLD if n_tokens < _SHORT_INPUT_TOKENS else _SCORE_THRESHOLD
        )
        if score < threshold:
            return None
        merged = self._try_extend_to_range(text, best)
        return merged if merged is not None else best

    def _try_extend_to_range(self, text: str, best: MatchResult) -> MatchResult | None:
        """If the quote spans into the following verse, widen the match."""
        assert best.verse is not None
        nxt = self.bible.lookup(best.book, best.chapter, best.verse + 1)
        if nxt is None:
            return None
        in_tokens = [t for t in _tokenize(text, self.lang) if t in self._index.idf]
        pair_tokens = _tokenize(best.text, self.lang) + _tokenize(nxt.text, self.lang)
        sm = SequenceMatcher(None, in_tokens, pair_tokens, autojunk=False)
        pair_matched = sum(b.size for b in sm.get_matching_blocks())
        solo = SequenceMatcher(
            None, in_tokens, _tokenize(best.text, self.lang), autojunk=False
        )
        solo_matched = sum(b.size for b in solo.get_matching_blocks())
        # require a meaningfully better fit before widening
        if pair_matched >= solo_matched + 3:
            return MatchResult(
                best.version, best.book, best.chapter, best.verse,
                f"{best.text} {nxt.text}", best.score, "quote",
                verse_end=best.verse + 1,
                book_display=best.book_display,
            )
        return None
