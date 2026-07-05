"""Live transcription with whisper.cpp (via the whispercpp pybind11 bindings).

Microphone audio is captured with sounddevice (PortAudio) into a rolling
buffer. Every ``step_ms`` the current window is re-transcribed and emitted
as a partial segment; when the window reaches ``window_ms`` it is committed
as final and the buffer keeps only a short overlap tail — the same
step/length/keep scheme as whisper.cpp's own ``stream`` example.
"""

from __future__ import annotations

import queue

from .base import EngineConfig, STTEngine, SegmentCallback
from .models import ensure_model

_KEEP_MS = 1000  # audio tail carried over after a committed window
# Windows quieter than this RMS never reach the model: whisper hallucinates
# training-data phrases ("다음 영상에서 만나요", "Thanks for watching") on
# silence, so silence must be dropped at the audio level.
_SILENCE_RMS = 0.0035


def _tokens_to_text(ctx) -> str:
    """Rebuild the transcript from raw token bytes.

    whisper tokenizes UTF-8 *bytes*, so a segment boundary can split a
    multi-byte character (3 bytes for hangul). The binding's per-segment
    ``full_get_segment_text`` then raises UnicodeDecodeError during its
    C++->str conversion. Concatenating every token's bytes first restores
    the split characters; only a genuinely truncated final char is dropped.
    """
    eot = ctx.eot_token
    raw = b""
    for seg in range(ctx.full_n_segments()):
        for t in range(ctx.full_n_tokens(seg)):
            token_id = ctx.full_get_token_id(seg, t)
            if token_id >= eot:  # timestamp/special tokens carry no text
                continue
            raw += ctx.token_to_bytes(token_id)
    return raw.decode("utf-8", errors="ignore")


class WhisperCppEngine(STTEngine):
    id = "whispercpp"
    label = "whisper.cpp (local, Metal/CPU)"

    def __init__(self, config: EngineConfig, on_segment: SegmentCallback):
        super().__init__(config, on_segment)
        self._whisper = None

    @classmethod
    def availability(cls) -> tuple[bool, str]:
        try:
            import whispercpp  # noqa: F401
        except ImportError:
            return False, "python package 'whispercpp' is not installed (pip install whispercpp)"
        try:
            import sounddevice  # noqa: F401
        except (ImportError, OSError) as e:
            return False, f"microphone capture unavailable: {e}"
        return True, "ready"

    def _load(self):
        from whispercpp import Whisper

        ensure_model(self.config.model, progress=lambda m: self._set_detail(m))
        self._set_detail(f"loading {self.config.model}")
        w = Whisper.from_pretrained(self.config.model)
        w.params.with_num_threads(self.config.threads)
        if self.config.model.endswith(".en"):
            w.params.with_language("en")
        else:
            w.params.with_language(self.config.language)
        w.params.with_suppress_non_speech_tokens(True)
        return w

    def _set_detail(self, detail: str) -> None:
        self.status.detail = detail

    @staticmethod
    def _transcribe(w, data) -> str:
        try:
            return w.transcribe(data).strip()
        except UnicodeDecodeError:
            # inference already ran; only the text conversion failed —
            # recover the full transcript from token bytes
            return _tokens_to_text(w.context).strip()

    def _run(self) -> None:
        import numpy as np
        import sounddevice as sd

        w = self._load()
        sample_rate = 16000
        step = int(sample_rate * self.config.step_ms / 1000)
        window = int(sample_rate * self.config.window_ms / 1000)
        keep = int(sample_rate * _KEEP_MS / 1000)

        audio_q: queue.Queue = queue.Queue()

        def _capture(indata, frames, time_info, status_flags):
            audio_q.put(indata[:, 0].copy())

        stream = sd.InputStream(
            samplerate=sample_rate,
            channels=1,
            dtype="float32",
            device=self.config.device_index,
            callback=_capture,
        )
        buffer = np.zeros(0, dtype=np.float32)
        pending = 0  # samples accumulated since last transcription

        with stream:
            try:
                device_name = sd.query_devices(stream.device)["name"]
            except Exception:
                device_name = "default input"
            self._set_detail(f"listening ({device_name})")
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
                    buffer = buffer[-keep:]  # nothing being said; don't feed
                    continue                 # silence to the model

                text = self._transcribe(w, buffer)
                if buffer.shape[0] >= window:
                    if text:
                        self.on_segment(text, True)
                    buffer = buffer[-keep:]
                elif text:
                    self.on_segment(text, False)

        # commit whatever is left in the buffer on stop
        if buffer.shape[0] > sample_rate // 2 and float(np.sqrt(np.mean(buffer**2))) >= _SILENCE_RMS:
            text = self._transcribe(w, buffer)
            if text:
                self.on_segment(text, True)
