"""The server splits text into voice clips exactly like the browser does.

tests/fixtures/speech_clips.json was produced by running speakable() + chunksOf() from
frontend/src/lib/speech.ts over every lesson phrase plus edge cases. If you change the
splitting on either side, change the other and regenerate the fixture.
"""

import json
from pathlib import Path

import pytest

from app.services.speech_text import FIRST_CLIP, HARD_MAX, clips_for, speakable
from app.services.tts import lesson_phrases

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "speech_clips.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", FIXTURE, ids=lambda c: c["text"][:40])
def test_matches_the_browser(case):
    assert clips_for(case["text"]) == case["clips"]


def test_fixture_covers_every_lesson_phrase():
    covered = {c["text"] for c in FIXTURE}
    assert set(lesson_phrases()) <= covered


def test_clips_rebuild_the_text_and_start_short():
    for case in FIXTURE:
        clips = case["clips"]
        # nothing lost or added (a single word longer than HARD_MAX is cut without a space)
        assert "".join(clips).replace(" ", "") == speakable(case["text"]).replace(" ", "")
        if clips:
            assert len(clips[0]) <= HARD_MAX
    long_starts = [c["clips"][0] for c in FIXTURE if len(c["clips"]) > 1]
    assert sum(len(c) <= FIRST_CLIP for c in long_starts) / len(long_starts) > 0.9
