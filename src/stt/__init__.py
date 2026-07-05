"""Live speech-to-text engines and system-based recommendation."""

from __future__ import annotations

from .base import EngineConfig, STTEngine, SegmentCallback
from .faster_whisper_engine import FasterWhisperEngine
from .mock_engine import MockEngine
from .models import (
    WHISPER_MODELS,
    default_model_for,
    ensure_model,
    is_model_cached,
    model_supports,
)
from .recommend import probe_system, recommend_engine, recommend_model
from .whispercpp_engine import WhisperCppEngine

ENGINES: dict[str, type[STTEngine]] = {
    cls.id: cls for cls in (WhisperCppEngine, FasterWhisperEngine, MockEngine)
}


def engine_availability() -> dict[str, tuple[bool, str]]:
    return {eid: cls.availability() for eid, cls in ENGINES.items()}


def create_engine(engine_id: str, config: EngineConfig, on_segment: SegmentCallback) -> STTEngine:
    if engine_id not in ENGINES:
        raise ValueError(f"Unknown engine {engine_id!r}. Choose from {list(ENGINES)}")
    return ENGINES[engine_id](config, on_segment)


def list_input_devices() -> list[dict]:
    """Available audio input devices (index, name, default flag)."""
    try:
        import sounddevice as sd
    except (ImportError, OSError):
        return []
    default_idx = None
    try:
        default_idx = sd.default.device[0]
    except Exception:
        pass
    devices = []
    for i, d in enumerate(sd.query_devices()):
        if d.get("max_input_channels", 0) > 0:
            devices.append(
                {"index": i, "name": d["name"], "default": i == default_idx}
            )
    return devices


__all__ = [
    "ENGINES",
    "EngineConfig",
    "STTEngine",
    "SegmentCallback",
    "WHISPER_MODELS",
    "create_engine",
    "default_model_for",
    "engine_availability",
    "ensure_model",
    "is_model_cached",
    "list_input_devices",
    "model_supports",
    "probe_system",
    "recommend_engine",
    "recommend_model",
]
