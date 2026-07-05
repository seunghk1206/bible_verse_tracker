"""Inspect the host system and recommend an STT engine + model size."""

from __future__ import annotations

import os
import platform
import subprocess
from dataclasses import dataclass, asdict


@dataclass
class SystemInfo:
    os: str
    arch: str
    cpu_count: int
    ram_gb: float
    apple_silicon: bool
    has_cuda: bool

    def to_dict(self) -> dict:
        return asdict(self)


def _total_ram_bytes() -> int:
    if platform.system() == "Darwin":
        try:
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True)
            return int(out.strip())
        except Exception:
            return 0
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError):
        return 0


def _has_cuda() -> bool:
    try:
        subprocess.check_output(["nvidia-smi", "-L"], stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def probe_system() -> SystemInfo:
    system = platform.system()
    arch = platform.machine()
    return SystemInfo(
        os=system,
        arch=arch,
        cpu_count=os.cpu_count() or 1,
        ram_gb=round(_total_ram_bytes() / 2**30, 1),
        apple_silicon=(system == "Darwin" and arch == "arm64"),
        has_cuda=_has_cuda(),
    )


def recommend_model(info: SystemInfo, language: str = "en") -> tuple[str, str]:
    """Pick a whisper model for *live* transcription on this machine."""
    if language == "ko":
        if info.ram_gb >= 16 and info.cpu_count >= 8:
            return (
                "small",
                "Korean needs a multilingual model; this machine handles 'small' "
                "live, which is markedly more accurate for Korean than 'base' "
                "(or try 'korean-small' with faster-whisper)",
            )
        return "base", "multilingual 'base' keeps Korean transcription latency down"
    if info.ram_gb >= 16 and info.cpu_count >= 8:
        return "base.en", "16GB+ RAM and 8+ cores handle base.en in real time with headroom"
    if info.ram_gb >= 8:
        return "base.en", "8GB+ RAM runs base.en; drop to tiny.en if transcription lags"
    return "tiny.en", "low memory system; tiny.en keeps latency down"


def recommend_engine(info: SystemInfo, availability: dict[str, tuple[bool, str]]) -> tuple[str, str]:
    """Pick an engine id given availability {engine_id: (available, reason)}."""
    fw_ok = availability.get("faster-whisper", (False, ""))[0]
    wc_ok = availability.get("whispercpp", (False, ""))[0]

    if info.has_cuda and fw_ok:
        return (
            "faster-whisper",
            "NVIDIA GPU detected — faster-whisper uses CUDA for the fastest transcription",
        )
    if info.apple_silicon and wc_ok:
        return (
            "whispercpp",
            "Apple Silicon detected — whisper.cpp ggml runs efficiently on this CPU "
            "with low memory overhead, ideal for live streaming",
        )
    if wc_ok:
        return ("whispercpp", "whisper.cpp is the lightest fully-local option on CPU")
    if fw_ok:
        return ("faster-whisper", "faster-whisper int8 CPU inference is available")
    return ("mock", "no speech engine is installed — demo script only (pip install whispercpp)")
