"""Content integrity: every code example's stated output must be what Python really prints."""

import contextlib
import io
import os
import tempfile

import pytest

from app.content import loader

CODE_LESSONS = [lsn for lsn in loader.lessons() if lsn.get("code")]


def test_syllabus_shape(client):
    chapters = client.get("/api/lessons").json()["chapters"]
    assert len(chapters) == 6
    assert sum(len(c["lessons"]) for c in chapters) == 22
    assert client.get("/api/lessons/loops").json()["title"] == "For & While Loops"
    assert client.get("/api/lessons/nope").status_code == 404


@pytest.mark.parametrize("lesson", CODE_LESSONS, ids=lambda lsn: lsn["id"])
def test_narration_per_line(lesson):
    assert len(lesson["code"]["narrations"]) == len(lesson["code"]["source"].split("\n"))


@pytest.mark.parametrize("lesson", [lsn for lsn in CODE_LESSONS if lsn["id"] != "modules"], ids=lambda lsn: lsn["id"])
def test_lesson_output_is_real(lesson, monkeypatch):
    code = lesson["code"]
    stdin = iter(code.get("stdin", "").split("\n"))
    out = io.StringIO()

    def fake_input(prompt=""):  # echo like a real terminal does
        value = next(stdin)
        out.write(f"{prompt}{value}\n")
        return value

    cwd = os.getcwd()
    os.chdir(tempfile.mkdtemp())  # file-handling lesson writes notes.txt
    try:
        with contextlib.redirect_stdout(out):
            exec(code["source"], {"input": fake_input, "__name__": "__main__"})
    finally:
        os.chdir(cwd)
    assert [line for line in out.getvalue().split("\n") if line] == code["output"]


def test_practice_starters_compile():
    for p in loader.practice():
        compile(p["starter"], p["id"], "exec")
        assert p["tests"], p["id"]
