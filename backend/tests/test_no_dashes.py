"""House style: no em/en dashes in the course content or in what the tutor says."""

import json
from pathlib import Path

import pytest

from app.llm.base import DashFilter, strip_dashes

EM, EN = chr(0x2014), chr(0x2013)  # em dash, en dash
ROOT = Path(__file__).resolve().parents[1] / "app"


def test_content_and_code_have_no_long_dashes():
    bad = [
        str(p.relative_to(ROOT))
        for p in ROOT.rglob("*")
        if p.suffix in {".py", ".json", ".md"} and (EM in (t := p.read_text(encoding="utf-8")) or EN in t)
    ]
    assert bad == []


def test_chapter_titles_use_a_colon():
    lessons = json.loads((ROOT / "content" / "lessons.json").read_text(encoding="utf-8"))
    items = lessons if isinstance(lessons, list) else lessons.get("lessons", [])
    assert items and all(": " in x["chapter"] for x in items)


@pytest.mark.parametrize(
    "raw,clean",
    [
        (f"Lists are flexible {EM} add and remove.", "Lists are flexible, add and remove."),
        (f"no{EM}spaces", "no, spaces"),
        (f"pages 1{EN}5 and 10{EM}20", "pages 1-5 and 10-20"),
        (f"Hinglish {EN} bilkul!", "Hinglish, bilkul!"),
        ("plain - hyphen stays", "plain - hyphen stays"),
    ],
)
def test_strip_dashes(raw, clean):
    assert strip_dashes(raw) == clean


@pytest.mark.parametrize("size", [1, 2, 3, 5, 100])
def test_dash_filter_matches_whole_text_however_it_is_chunked(size):
    text = f"A loop repeats {EM} again and again.  Use range(1, 5) {EM}it stops at 4 {EM} then ends. Rows 2{EN}3. Done {EM}"
    f = DashFilter()
    out = "".join(f.feed(text[i : i + size]) for i in range(0, len(text), size)) + f.flush()
    assert EM not in out and EN not in out
    assert out == strip_dashes(text)
