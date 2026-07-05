"""Whisper model registry: sizes, language support, engine support, downloads.

whispercpp 0.0.17 ships model URLs that now 404/401 (the upstream dataset
moved), so ggml models are fetched here from the current HuggingFace
location and placed in whispercpp's cache directory, where
``from_pretrained`` finds them without ever hitting its stale URL.

faster-whisper models (including the Korean fine-tune) are downloaded by
faster-whisper itself into the HuggingFace cache.
"""

from __future__ import annotations

import os
import urllib.request
from dataclasses import dataclass
from pathlib import Path

_HF_GGML_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-{name}.bin"


@dataclass(frozen=True)
class ModelInfo:
    download_mb: int
    ram_mb: int
    note: str
    languages: str  # "en" (English-only), "ko" (Korean-specific), "multi"
    engines: tuple[str, ...] | None = None  # None -> any engine
    hf_repo: str | None = None  # CTranslate2 repo (faster-whisper only)


WHISPER_MODELS: dict[str, ModelInfo] = {
    "tiny.en": ModelInfo(75, 390, "fastest, lowest accuracy", "en"),
    "tiny": ModelInfo(75, 390, "fastest, all languages", "multi"),
    "base.en": ModelInfo(142, 500, "good speed/accuracy balance for live use", "en"),
    "base": ModelInfo(142, 500, "good live balance, all languages", "multi"),
    "small.en": ModelInfo(466, 1000, "better accuracy, ~2x slower than base", "en"),
    "small": ModelInfo(466, 1000, "better accuracy, all languages (good for Korean)", "multi"),
    "medium.en": ModelInfo(1500, 2600, "high accuracy, heavy for live use", "en"),
    "medium": ModelInfo(1500, 2600, "high accuracy, all languages, heavy", "multi"),
    "large-v1": ModelInfo(2900, 4700, "highest accuracy, not for live use on CPU", "multi"),
    "korean-small": ModelInfo(
        480, 1100,
        "small fine-tuned for Korean speech (community model ghost613/"
        "faster-whisper-small_korean-zeroth)",
        "ko",
        engines=("faster-whisper",),
        hf_repo="ghost613/faster-whisper-small_korean-zeroth",
    ),
}


def model_supports(name: str, language: str | None = None, engine: str | None = None) -> tuple[bool, str]:
    """Can ``name`` be used with this language/engine? -> (ok, reason)."""
    info = WHISPER_MODELS.get(name)
    if info is None:
        return False, f"unknown model {name!r}"
    if language is not None and info.languages not in ("multi", language):
        label = {"en": "English-only model", "ko": "Korean-only model"}[info.languages]
        return False, label
    if engine is not None and info.engines is not None and engine not in info.engines:
        return False, f"only available with: {', '.join(info.engines)}"
    if engine == "mock":
        return True, "ok"  # mock ignores the model entirely
    return True, "ok"


def default_model_for(language: str, engine: str | None = None) -> str:
    """A safe model for this language (used when settings become incompatible)."""
    if language == "ko":
        return "small" if engine != "faster-whisper" else "small"
    return "base.en"


def model_cache_dir() -> Path:
    data_home = os.environ.get(
        "XDG_DATA_HOME", os.path.join(os.path.expanduser("~"), ".local", "share")
    )
    return Path(data_home) / "whispercpp"


def model_path(name: str) -> Path:
    return model_cache_dir() / f"ggml-{name}.bin"


def is_model_cached(name: str) -> bool:
    info = WHISPER_MODELS.get(name)
    if info is None:
        return False
    if info.hf_repo is not None:
        hub = Path(os.path.expanduser("~/.cache/huggingface/hub"))
        return (hub / ("models--" + info.hf_repo.replace("/", "--"))).exists()
    return model_path(name).exists()


def ensure_model(name: str, progress=None) -> Path:
    """Download the ggml model ``name`` into the whispercpp cache if missing."""
    info = WHISPER_MODELS.get(name)
    if info is None:
        raise ValueError(f"Unknown whisper model {name!r}. Choose from {list(WHISPER_MODELS)}")
    if info.hf_repo is not None:
        raise ValueError(
            f"model {name!r} is a faster-whisper (CTranslate2) model; "
            "it has no ggml file for whisper.cpp"
        )
    path = model_path(name)
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    url = _HF_GGML_URL.format(name=name)
    if progress:
        progress(f"downloading {name} model ({info.download_mb} MB)...")
    urllib.request.urlretrieve(url, tmp)
    tmp.rename(path)
    return path
