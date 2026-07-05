"""Common interface for live speech-to-text engines."""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable

# on_segment(text, final): `final` marks a committed window — text before it
# will not be revised further. Non-final text is the engine's current best
# guess for the rolling window and may change between calls.
SegmentCallback = Callable[[str, bool], None]


@dataclass
class EngineConfig:
    model: str = "base.en"
    language: str = "en"    # transcription language ("en", "ko")
    device_index: int | None = None  # None -> system default input
    step_ms: int = 3000     # how often the rolling window is re-transcribed
    window_ms: int = 10000  # rolling audio window; committed when full
    threads: int = 4


@dataclass
class EngineStatus:
    running: bool = False
    detail: str = ""
    error: str | None = None


class STTEngine(ABC):
    id: str = ""
    label: str = ""

    def __init__(self, config: EngineConfig, on_segment: SegmentCallback):
        self.config = config
        self.on_segment = on_segment
        self.status = EngineStatus()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    # -------------------------------------------------------------- control

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self.status = EngineStatus(running=True, detail="starting")
        self._thread = threading.Thread(target=self._guarded_run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)
        self.status.running = False
        self.status.detail = "stopped"

    def _guarded_run(self) -> None:
        try:
            self._run()
        except Exception as e:  # surface engine crashes to the UI
            self.status.error = f"{type(e).__name__}: {e}"
        finally:
            self.status.running = False

    # --------------------------------------------------------- to implement

    @abstractmethod
    def _run(self) -> None:
        """Blocking capture/transcribe loop; poll ``self._stop``."""

    @classmethod
    @abstractmethod
    def availability(cls) -> tuple[bool, str]:
        """(available, reason/hint)."""
