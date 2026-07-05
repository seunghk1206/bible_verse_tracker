"""Scripted 'transcription' for demos and UI testing — no mic, no model."""

from __future__ import annotations

from .base import STTEngine

_SCRIPTS = {
    "en": [
        "good morning everyone let us open our bibles",
        "Genesis 1 1",
        "in the beginning God created the heavens and the earth",
        "let us also remember John chapter three verse sixteen",
        "for God so loved the world that he gave his only begotten son",
        "turn with me to psalm twenty three",
        "the lord is my shepherd I shall not want",
        "now a word about our potluck next saturday",
    ],
    "ko": [
        "안녕하세요 여러분 다같이 성경을 펴시겠습니다",
        "창세기 1장 1절",
        "태초에 하나님이 천지를 창조하시니라",
        "요한복음 3장 16절 말씀도 기억합시다",
        "하나님이 세상을 이처럼 사랑하사 독생자를 주셨으니",
        "시편 23편으로 가보겠습니다",
        "여호와는 나의 목자시니 내게 부족함이 없으리로다",
        "다음 주 토요일 친교 모임 안내입니다",
    ],
}


class MockEngine(STTEngine):
    id = "mock"
    label = "Demo script (no microphone)"

    @classmethod
    def availability(cls) -> tuple[bool, str]:
        return True, "always available; emits a scripted demo sermon"

    def _run(self) -> None:
        self.status.detail = "playing demo script"
        script = _SCRIPTS.get(self.config.language, _SCRIPTS["en"])
        i = 0
        while not self._stop.is_set():
            line = script[i % len(script)]
            # emit a growing partial, then commit — mimics live behaviour
            words = line.split()
            for cut in range(2, len(words), 3):
                if self._stop.wait(0.7):
                    return
                self.on_segment(" ".join(words[:cut]), False)
            if self._stop.wait(0.7):
                return
            self.on_segment(line, True)
            i += 1
