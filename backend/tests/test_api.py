from fastapi.testclient import TestClient

from app.main import app

local = TestClient(app, base_url="http://127.0.0.1:8765")
H = {"X-Render-Studio": "1"}


def test_templates_include_the_tested_presets():
    ids = [t["id"] for t in local.get("/api/templates").json()]
    assert {"fast", "balanced", "high", "original", "fast_2x_60fps"} <= set(ids)


def test_export_presets_are_listed():
    body = local.get("/api/exports").json()
    ids = [p["id"] for p in body["presets"]]
    assert ids[0] == "original" and {"youtube_1080p", "youtube_4k", "vertical", "instagram_square"} <= set(ids)
    assert body["platform_max_fps"] == 60


def test_preview_of_unknown_job_is_404():
    assert local.get("/api/jobs/nope/preview").status_code == 404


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


def test_file_check_errors_block_start_unless_render_anyway(monkeypatch):
    from app import main

    broken = {"id": "broken_meshes", "level": "error", "title": "2 broken meshes", "detail": "", "items": [],
              "how": None, "fix": "repair"}
    info = {"frame_start": 1, "frame_end": 10, "frame_step": 1, "fps": 24, "fps_base": 1.0,
            "resolution_x": 1200, "resolution_y": 720, "resolution_percent": 100, "engine": "BLENDER_EEVEE",
            "eevee_samples": 64, "cycles_samples": 32, "camera_cuts": [], "checks": [broken]}
    monkeypatch.setattr(main, "inspect_blend", lambda path, exe: info)
    submitted = []
    monkeypatch.setattr(main.queue, "submit", submitted.append)
    spec = {"blend_file": "C:/x.blend", "output": {"folder": "C:/out", "filename": "v"}}

    blocked = local.post("/api/jobs", json=spec, headers=H)
    assert blocked.status_code == 400 and "2 broken meshes" in blocked.json()["detail"]
    assert not submitted

    anyway = local.post("/api/jobs", json={**spec, "ignore_check_errors": True}, headers=H)
    assert anyway.status_code == 200 and len(submitted) == 1


def test_repair_rejects_a_missing_search_folder(monkeypatch):
    from app import blend

    monkeypatch.setattr(blend, "inspect_blend", lambda path, exe: {"checks": []})
    r = local.post("/api/blend/repair", json={"path": "C:/x.blend", "search_dir": "C:/no/such/folder"}, headers=H)
    assert r.status_code == 400 and "Folder not found" in r.json()["detail"]
