# Live Time Bible Verse Tracker

[![tests](https://github.com/seunghk1206/bible_verse_tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/seunghk1206/bible_verse_tracker/actions/workflows/tests.yml)

> Picking this project up? Start with [HANDOFF.md](HANDOFF.md) — it links
> to per-component docs in [docs/](docs/) and lists the environment
> gotchas.

This module automatically tracks bible verses from a recorded sermon. It
live-transcribes speech from the system microphone (whisper.cpp) and matches
what is being said to bible verses — in either direction:

- **Reference → verse**: "Genesis 1 1", "Genesis 1, 1", "gen 1:1", "first
  john four seven", "turn with me to psalm twenty three" all resolve to the
  verse/chapter text.
- **Quote → reference**: "In the beginning God created the heavens and the
  earth" resolves to Genesis 1:1 (fuzzy — tolerant of transcription noise,
  filler words, and partial quotes). Returns `None` when no verse clears
  the confidence threshold.

Seven public-domain translations are supported — six English (ASV, KJV,
BSB, BBE, YLT, Darby) plus Korean 개역한글 (KorRV); data auto-downloads to
`data/` on first use. `--language ko` (or the admin page) switches both
the bible and speech detection to Korean: "창세기 1장 1절",
"요한복음 삼장 십육절", and quoted verses all resolve, with Korean book
names in the UI.

## Screenshots

**Main UI** — what you see at `http://localhost:<port>/` while the app is
listening. The header shows live status (mic device in use, language,
bible version, active engine) and a day/night toggle; below that, the
current-verse card shows the last detected reference (or an idle
placeholder while it waits), the live transcript streams recognized
speech line by line, verse history lists everything detected so far, and
the "try the matcher" box lets you type a reference or quote by hand:

![Main UI at a glance — header status pills, current verse card, live transcript, verse history, and the matcher input box](data/images/webpage.png)

**Admin UI** — what you see at `http://localhost:<admin-port>/`. From top
to bottom (scroll up for the system info and hardware-based
recommendation, not pictured): a Listening panel to start/stop the
microphone and pick an input device, a Language selector (English /
한국어), a Speech-to-text engine selector (whisper.cpp / faster-whisper /
demo, with a "recommended" badge and live availability), and further down
a whisper model list and bible version list — each option that isn't
compatible with the current language/engine renders disabled with the
reason:

![Admin UI at a glance — listening controls, language choice, and speech-to-text engine selection with a recommended badge](data/images/admin.png)

## Setup

Python **3.10/3.11** is required for the `whispercpp` bindings (their build
toolchain compiles against Python 3.10 — the extension will not import on
3.12+). With conda:

```bash
conda create -n bible python=3.10
conda activate bible
pip install -r requirements.txt
git submodule update --init   # whispercpp sources (reference/optional)
```

ggml models are fetched automatically on first run (the stale download URL
inside the `whispercpp` package is bypassed).

## Run

```bash
python main.py                        # main UI :1000, admin UI :1001, mic on
python main.py --port 8080 --admin-port 8081
python main.py --version KJV          # pick the translation
python main.py --engine mock          # demo without a microphone
python main.py --no-listen            # start UIs only; start mic from admin
python main.py --list-devices         # show audio input devices
```

Launch with a python that has the speech packages installed (the conda
env from Setup). If they are missing, the app still starts but only the
demo engine is available — the admin page and the startup banner say why.

- **Main UI** (`--port`, default 1000): live transcript, current verse,
  match history, and an interactive "try the matcher" box.
- **Admin UI** (`--admin-port`, default 1001): bible version, STT engine
  selection (whisper.cpp / faster-whisper / demo) with a recommendation
  based on your hardware, whisper model size, input device, and mic
  start/stop.

If `localhost:<port>` doesn't load even though the terminal shows the
server running, another local process (commonly an editor's dev-server
helper) may already be squatting on that port — check with
`lsof -nP -iTCP:<port> -sTCP:LISTEN` and pick a free port with `--port`
if so.

## Tests

Unit tests cover verse recognition end-to-end without any audio, model, or
GPU — the matcher against reference/quote inputs, the whisper hallucination
filter, and the mock engine's scripted sermon fed through the matcher (see
`tests/test_mock_pipeline.py`). They run on every push/PR via GitHub
Actions ([.github/workflows/tests.yml](.github/workflows/tests.yml)) on
Python 3.10–3.12.

```bash
pip install pytest
pytest tests/ -v                 # all suites

# each file is also runnable standalone (no pytest needed):
python tests/test_matcher.py
python tests/test_textfilter.py
python tests/test_mock_pipeline.py
```

The bible JSONs the tests need are downloaded automatically on first run
(and cached in CI), so no data setup is required.

## Layout

```
main.py              launcher
src/main.py          arg parsing + startup wiring
src/matcher/         reference parsing + fuzzy verse matching (per version)
src/stt/             mic capture + whisper.cpp / faster-whisper / mock engines
src/ui/              stdlib HTTP servers + SSE, static pages
src/state.py         shared app state (settings, transcript, events)
data/                translation JSONs (auto-downloaded, scrollmapper schema)
whispercpp/          git submodule: pybind11 bindings for whisper.cpp
```

## Korean Version
Korean version is available as a demo. The audio detection models' fidelity, however, is quite low, so it might be better to run it on a gpu with bigger models.