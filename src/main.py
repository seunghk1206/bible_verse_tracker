"""Application entry point.

Starts the main web UI (default :8000), the admin UI (default :8001), and —
unless told otherwise — live transcription from the system microphone using
whisper.cpp, feeding every recognized segment through the verse matcher.
"""

from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path

# Absolute imports + path bootstrap so every invocation works the same:
#   python main.py            (root launcher)
#   python -m src.main
#   python src/main.py        (direct script run — no parent package)
#   cd src && python main.py
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.matcher.data import (
    DEFAULT_VERSION,
    DEFAULT_VERSION_BY_LANG,
    LANGUAGES,
    available_versions,
    normalize_version,
    version_language,
)
from src.state import AppState, Settings
from src.stt import (
    ENGINES,
    WHISPER_MODELS,
    engine_availability,
    list_input_devices,
    probe_system,
    recommend_engine,
    recommend_model,
)
from src.ui import make_admin_server, make_main_server


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="bible-verse-tracker",
        description="Live-transcribe speech and track the bible verses being "
        "referenced or quoted.",
    )
    parser.add_argument(
        "--port", type=int, default=1000, help="main UI port (default: 1000)"
    )
    parser.add_argument(
        "--admin-port", type=int, default=1001, help="admin UI port (default: 1001)"
    )
    parser.add_argument(
        "--language", choices=list(LANGUAGES), default="en",
        help="bible + speech language (default: en)",
    )
    parser.add_argument(
        "--version", "--bible-version", dest="version", default=None,
        metavar="CODE",
        help=f"bible version: {', '.join(available_versions())} "
        f"(default: {DEFAULT_VERSION} for en, {DEFAULT_VERSION_BY_LANG['ko']} for ko)",
    )
    parser.add_argument(
        "--engine", choices=list(ENGINES), default=None,
        help="speech-to-text engine (default: auto-recommended for this system)",
    )
    parser.add_argument(
        "--model", choices=list(WHISPER_MODELS), default=None,
        help="whisper model size (default: auto-recommended for this system)",
    )
    parser.add_argument(
        "--device", type=int, default=None, metavar="INDEX",
        help="audio input device index (default: system default; see --list-devices)",
    )
    parser.add_argument(
        "--no-listen", action="store_true",
        help="start the UIs without opening the microphone (start it from the admin page)",
    )
    parser.add_argument(
        "--list-devices", action="store_true", help="list audio input devices and exit"
    )
    return parser.parse_args(argv)


def main(argv=None) -> None:
    args = parse_args(argv)

    if args.list_devices:
        devices = list_input_devices()
        if not devices:
            print("no input devices found (is sounddevice installed?)")
        for d in devices:
            marker = "  (default)" if d["default"] else ""
            print(f"  [{d['index']}] {d['name']}{marker}")
        return

    system = probe_system()
    availability = engine_availability()
    rec_engine, engine_reason = recommend_engine(system, availability)
    rec_model, model_reason = recommend_model(system, args.language)

    engine = args.engine or rec_engine
    model = args.model or rec_model
    version = args.version or DEFAULT_VERSION_BY_LANG[args.language]
    code = normalize_version(version)
    if args.version is not None and code is not None and version_language(code) != args.language:
        print(
            f"error: --version {code} is a {version_language(code)!r} bible "
            f"but --language is {args.language!r}"
        )
        return

    state = AppState(
        Settings(
            version=version,
            language=args.language,
            engine=engine,
            model=model,
            device_index=args.device,
            port=args.port,
            admin_port=args.admin_port,
        )
    )

    print(f"loading bible version {version}...")
    matcher = state.matcher  # eager-load + validate the translation data
    print(f"  {matcher.version}: {len(matcher.bible.verses)} verses indexed")

    if args.engine is None:
        print(f"engine: {engine} (recommended — {engine_reason})")
    else:
        print(f"engine: {engine}")
    if args.model is None:
        print(f"model:  {model} (recommended — {model_reason})")
    else:
        print(f"model:  {model}")

    main_server = make_main_server(state, args.port)
    admin_server = make_admin_server(state, args.admin_port)
    threading.Thread(target=main_server.serve_forever, daemon=True).start()
    threading.Thread(target=admin_server.serve_forever, daemon=True).start()
    print(f"main UI:  http://localhost:{args.port}")
    print(f"admin UI: http://localhost:{args.admin_port}")

    if args.no_listen:
        print("microphone not started (--no-listen); use the admin page to start it")
    else:
        ok, reason = availability[engine]
        if ok:
            state.start_listening()
            if engine == "mock":
                print("demo engine running — no microphone in use (Ctrl-C to quit)")
            else:
                print("listening on the system microphone... (Ctrl-C to quit)")
        else:
            print(f"NOT listening: engine {engine!r} unavailable — {reason}")
            print("fix the engine or pick another on the admin page, then press Start")

    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print("\nshutting down...")
        state.stop_listening()
        main_server.shutdown()
        admin_server.shutdown()


if __name__ == "__main__":
    main()
