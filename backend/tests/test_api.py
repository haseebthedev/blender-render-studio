from fastapi.testclient import TestClient

from app.main import app

local = TestClient(app, base_url="http://127.0.0.1:8765")
H = {"X-Render-Studio": "1"}


def test_templates_include_the_tested_presets():
    ids = [t["id"] for t in local.get("/api/templates").json()]
    assert {"fast", "balanced", "high", "original", "fast_2x_60fps"} <= set(ids)


def test_other_hosts_are_refused():
    other = TestClient(app, base_url="http://evil.example.com")
    assert other.get("/api/templates").status_code == 403


def test_changes_need_the_header():
    body = {"name": "x", "render": {}, "enhance": {}}
    assert local.post("/api/templates", json=body).status_code == 403


def test_bad_blend_path_is_a_clear_400():
    r = local.get("/api/blend", params={"path": "C:/nope/missing.blend"})
    assert r.status_code == 400 and "Not a .blend file" in r.json()["detail"]


def test_job_with_bad_settings_is_rejected():
    spec = {"blend_file": "C:/nope/missing.blend", "output": {"folder": "C:/out", "filename": "v"}}
    assert local.post("/api/jobs", json=spec, headers=H).status_code == 400
