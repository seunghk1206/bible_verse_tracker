"""Live transcription with faster-whisper (CTranslate2), if installed.

Same rolling-window scheme as the whisper.cpp engine; useful on machines
with an NVIDIA GPU or where CTranslate2's int8 CPU path beats ggml.
"""

from __future__ import annotations

import queue

from .base import EngineConfig, STTEngine, SegmentCallback
from .models import WHISPER_MODELS

_KEEP_MS = 1000
_SILENCE_RMS = 0.0035  # see whispercpp_engine — anti-hallucination gate


def _resolve_model(name: str) -> str:
    """ggml-style name -> faster-whisper model id (size name or HF repo)."""
    info = WHISPER_MODELS.get(name)
    if info is not None and info.hf_repo is not None:
        return info.hf_repo
    return name  # size names (tiny/base.en/...) are shared


class FasterWhisperEngine(STTEngine):
    id = "faster-whisper"
    label = "faster-whisper (CTranslate2)"

    @classmethod
    def availability(cls) -> tuple[bool, str]:
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            return False, "python package 'faster-whisper' is not installed (pip install faster-whisper)"
        try:
            import sounddevice  # noqa: F401
        except (ImportError, OSError) as e:
            return False, f"microphone capture unavailable: {e}"
        return True, "ready"

    def _run(self) -> None:
        import numpy as np
        import sounddevice as sd
        from faster_whisper import WhisperModel

        self.status.detail = f"loading {self.config.model}"
        model = WhisperModel(
            _resolve_model(self.config.model),
            device="auto",
            compute_type="int8",
            cpu_threads=self.config.threads,
        )
        language = self.config.language

        sample_rate = 16000
        step = int(sample_rate * self.config.step_ms / 1000)
        window = int(sample_rate * self.config.window_ms / 1000)
        keep = int(sample_rate * _KEEP_MS / 1000)

        audio_q: queue.Queue = queue.Queue()

        def _capture(indata, frames, time_info, status_flags):
            audio_q.put(indata[:, 0].copy())

        def _transcribe(buf) -> str:
            segments, _ = model.transcribe(buf, language=language, beam_size=1)
            return " ".join(s.text.strip() for s in segments).strip()

        stream = sd.InputStream(
            samplerate=sample_rate,
            channels=1,
            dtype="float32",
            device=self.config.device_index,
            callback=_capture,
        )
        buffer = np.zeros(0, dtype=np.float32)
        pending = 0

        with stream:
            try:
                device_name = sd.query_devices(stream.device)["name"]
            except Exception:
                device_name = "default input"
            self.status.detail = f"listening ({device_name})"
            while not self._stop.is_set():
                try:
                    chunk = audio_q.get(timeout=0.25)
                except queue.Empty:
                    continue
                buffer = np.concatenate([buffer, chunk])
                pending += len(chunk)
                if pending < step:
                    continue
                pending = 0

                if float(np.sqrt(np.mean(buffer**2))) < _SILENCE_RMS:
                    buffer = buffer[-keep:]
                    continue

                text = _transcribe(buffer)
                if buffer.shape[0] >= window:
                    if text:
                        self.on_segment(text, True)
                    buffer = buffer[-keep:]
                elif text:
                    self.on_segment(text, False)

        if buffer.shape[0] > sample_rate // 2 and float(np.sqrt(np.mean(buffer**2))) >= _SILENCE_RMS:
            text = _transcribe(buffer)
            if text:
                self.on_segment(text, True)
