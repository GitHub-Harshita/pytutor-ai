"""Single-container mode: the backend also serves the built frontend (Hugging Face Spaces)."""

import importlib
import os

from fastapi.testclient import TestClient


def test_serves_frontend_and_keeps_api(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>PyTutor</title>")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "pyodide").mkdir()
    (tmp_path / "pyodide" / "pyodide.asm.wasm").write_bytes(b"\\0asm")
    (tmp_path / "secret.txt").write_text("x")

    from app.core import config

    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    config.get_settings.cache_clear()
    import app.main as main

    main = importlib.reload(main)
    try:
        with TestClient(main.app) as c:
            r = c.get("/")
            assert r.status_code == 200 and "PyTutor" in r.text
            assert "x-frame-options" not in r.headers  # must work inside Hugging Face's iframe
            assert c.get("/some/deep/link").text == r.text  # SPA fallback
            a = c.get("/assets/app.js")
            assert a.status_code == 200 and "immutable" in a.headers["cache-control"]
            assert c.get("/pyodide/pyodide.asm.wasm").headers["content-type"] == "application/wasm"
            assert c.get("/health").json()["status"] == "ok"
            assert c.get("/api/does-not-exist").status_code == 404
            assert c.get("/api/lessons/all").status_code in (200, 401)
            assert "PyTutor" in c.get("/../../etc/passwd").text  # traversal falls back to index.html
    finally:
        monkeypatch.delenv("STATIC_DIR")
        config.get_settings.cache_clear()
        importlib.reload(main)
    assert os.environ.get("STATIC_DIR") is None
