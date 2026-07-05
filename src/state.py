"""Shared application state: settings, matcher, engine, transcript, events.

Both HTTP servers and the STT engine thread talk to one AppState instance.
Mutations are serialized with a lock; UI clients receive changes through
subscriber queues feeding Server-Sent Events streams.
"""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass, field

from .matcher import BibleMatcher
from .matcher.data import (
    DEFAULT_VERSION,
    DEFAULT_VERSION_BY_LANG,
    LANGUAGES,
    available_versions,
    normalize_version,
    version_language,
)
from .stt import (
    EngineConfig,
    WHISPER_MODELS,
    create_engine,
    default_model_for,
    engine_availability,
    is_model_cached,
    list_input_devices,
    model_supports,
    probe_system,
    recommend_engine,
    recommend_model,
)
from .stt.textfilter import clean_transcript

MAX_TRANSCRIPT = 200
MAX_MATCHES = 100


@dataclass
class Settings:
    version: str = DEFAULT_VERSION
    language: str = "en"
    engine: str = "whispercpp"
    model: str = "base.en"
    device_index: int | None = None
    port: int = 8000
    admin_port: int = 8001
    step_ms: int = 3000
    window_ms: int = 10000

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "language": self.language,
            "engine": self.engine,
            "model": self.model,
            "device_index": self.device_index,
            "port": self.port,
            "admin_port": self.admin_port,
            "step_ms": self.step_ms,
            "window_ms": self.window_ms,
        }


@dataclass
class AppState:
    settings: Settings = field(default_factory=Settings)

    def __post_init__(self):
        self._lock = threading.RLock()
        self._subscribers: list[queue.Queue] = []
        self._matcher: BibleMatcher | None = None
        self._matcher_version: str | None = None
        self._engine = None
        self.transcript: list[dict] = []  # committed segments
        self.partial: str = ""            # current in-flight window text
        self.matches: list[dict] = []     # match history (deduped)
        self.system = probe_system()

    # ------------------------------------------------------------- matcher

    @property
    def matcher(self) -> BibleMatcher:
        with self._lock:
            if self._matcher is None or self._matcher_version != self.settings.version:
                self._matcher = BibleMatcher(self.settings.version)
                self._matcher_version = self._matcher.version
                self.settings.version = self._matcher.version
            return self._matcher

    def match_text(self, text: str) -> dict:
        """Explorer helper: threshold match + top raw candidates."""
        m = self.matcher
        result = m.match(text)
        candidates = m.search(text, top_k=5)
        return {
            "query": text,
            "match": result.to_dict() if result else None,
            "candidates": [c.to_dict() for c in candidates],
        }

    # -------------------------------------------------------------- engine

    def _make_engine(self):
        cfg = EngineConfig(
            model=self.settings.model,
            language=self.settings.language,
            device_index=self.settings.device_index,
            step_ms=self.settings.step_ms,
            window_ms=self.settings.window_ms,
            threads=max(4, (self.system.cpu_count or 4) - 2),
        )
        return create_engine(self.settings.engine, cfg, self._on_segment)

    def start_listening(self) -> None:
        with self._lock:
            if self._engine and self._engine.status.running:
                return
            self._engine = self._make_engine()
            self._engine.start()
        self.publish({"type": "status", "status": self.engine_status()})

    def stop_listening(self) -> None:
        with self._lock:
            engine = self._engine
        if engine:
            engine.stop()
        self.publish({"type": "status", "status": self.engine_status()})

    def engine_status(self) -> dict:
        with self._lock:
            e = self._engine
            return {
                "engine": self.settings.engine,
                "running": bool(e and e.status.running),
                "detail": e.status.detail if e else "",
                "error": e.status.error if e else None,
            }

    # ------------------------------------------------------------ settings

    def apply_settings(self, updates: dict) -> dict:
        """Apply admin settings; restarts the engine if one was running.

        A language change re-syncs the bible version and model to compatible
        defaults; explicit version/model choices must match the language.
        """
        with self._lock:
            was_running = bool(self._engine and self._engine.status.running)
            errors = {}
            if "language" in updates:
                lang = str(updates["language"])
                if lang not in LANGUAGES:
                    errors["language"] = f"unknown language {lang!r}"
                else:
                    self.settings.language = lang
                    if version_language(self.settings.version) != lang:
                        self.settings.version = DEFAULT_VERSION_BY_LANG[lang]
                    ok, _ = model_supports(
                        self.settings.model, lang, self.settings.engine
                    )
                    if not ok:
                        self.settings.model = default_model_for(lang, self.settings.engine)
            if "engine" in updates:
                if updates["engine"] not in engine_availability():
                    errors["engine"] = f"unknown engine {updates['engine']!r}"
                else:
                    self.settings.engine = updates["engine"]
                    ok, _ = model_supports(
                        self.settings.model, self.settings.language, self.settings.engine
                    )
                    if not ok:  # e.g. korean-small then switching to whispercpp
                        self.settings.model = default_model_for(
                            self.settings.language, self.settings.engine
                        )
            if "version" in updates:
                code = normalize_version(str(updates["version"]))
                if code is None:
                    errors["version"] = f"unknown version {updates['version']!r}"
                elif version_language(code) != self.settings.language:
                    errors["version"] = (
                        f"{code} is a {version_language(code)!r} bible; "
                        f"current language is {self.settings.language!r}"
                    )
                else:
                    self.settings.version = code
            if "model" in updates:
                ok, reason = model_supports(
                    str(updates["model"]), self.settings.language, self.settings.engine
                )
                if not ok:
                    errors["model"] = f"{updates['model']}: {reason}"
                else:
                    self.settings.model = updates["model"]
            if "device_index" in updates:
                d = updates["device_index"]
                self.settings.device_index = None if d in (None, "", "default") else int(d)

        if was_running:
            self.stop_listening()
            self.start_listening()
        # touch matcher so version changes load eagerly (and validate)
        _ = self.matcher
        self.publish({"type": "settings", "settings": self.settings.to_dict()})
        return {"ok": not errors, "errors": errors, "settings": self.settings.to_dict()}

    def admin_snapshot(self) -> dict:
        avail = engine_availability()
        rec_engine, engine_reason = recommend_engine(self.system, avail)
        rec_model, model_reason = recommend_model(self.system, self.settings.language)

        def _model_entry(name: str, info) -> dict:
            compatible, reason = model_supports(
                name, self.settings.language, self.settings.engine
            )
            return {
                "download_mb": info.download_mb,
                "ram_mb": info.ram_mb,
                "note": info.note,
                "cached": is_model_cached(name),
                "compatible": compatible,
                "reason": "" if compatible else reason,
            }

        return {
            "settings": self.settings.to_dict(),
            "status": self.engine_status(),
            "system": self.system.to_dict(),
            "languages": LANGUAGES,
            "versions": available_versions(),
            "engines": {
                eid: {"available": ok, "reason": reason, "recommended": eid == rec_engine}
                for eid, (ok, reason) in avail.items()
            },
            "recommendation": {
                "engine": rec_engine,
                "engine_reason": engine_reason,
                "model": rec_model,
                "model_reason": model_reason,
            },
            "models": {
                name: _model_entry(name, info) for name, info in WHISPER_MODELS.items()
            },
            "devices": list_input_devices(),
        }

    # ----------------------------------------------------------- transcript

    def _on_segment(self, text: str, final: bool) -> None:
        """Called from the engine thread for every partial/committed window."""
        text = clean_transcript(text)
        if not text:
            # silence hallucination or empty — clear any stale partial
            if final:
                with self._lock:
                    self.partial = ""
                self.publish({"type": "segment", "text": "", "final": True, "match": None})
            return
        match = None
        try:
            m = self.matcher.match(text)
            match = m.to_dict() if m else None
        except Exception:
            pass

        with self._lock:
            if final:
                entry = {"time": time.time(), "text": text, "match": match}
                self.transcript.append(entry)
                del self.transcript[:-MAX_TRANSCRIPT]
                self.partial = ""
            else:
                self.partial = text

            if match is not None:
                last = self.matches[-1] if self.matches else None
                if last is None or last["ref"] != match["ref"]:
                    self.matches.append({"time": time.time(), **match})
                    del self.matches[:-MAX_MATCHES]
                    self.publish({"type": "match", "match": match})

        self.publish(
            {"type": "segment", "text": text, "final": final, "match": match}
        )

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "settings": self.settings.to_dict(),
                "status": self.engine_status(),
                "partial": self.partial,
                "transcript": self.transcript[-50:],
                "matches": self.matches[-20:],
            }

    # --------------------------------------------------------------- events

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=500)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def publish(self, event: dict) -> None:
        with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            try:
                q.put_nowait(event)
            except queue.Full:
                pass
