"""Render Studio web server: the API used by the React page, plus the built page itself.

Run from the backend folder:  python -m uvicorn app.main:app --port 8765
"""

import asyncio
import os
import re
import subprocess
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import dialogs, exports, templates
from .blend import BlendError, check_errors, inspect_blend, repair_blend
from .config import FRONTEND_DIST, REALESRGAN, RIFE, AppSettings, detect_blender, load_settings, save_settings
from .jobqueue import JobQueue
from .models import EnhanceSettings, Job, JobSpec, RenderSettings
from .pipeline.estimate import disk_needed_gb, job_estimates
from .pipeline.plan import build_steps, make_plan
from .store import JobStore
from .system import SystemMonitor

store = JobStore()
monitor = SystemMonitor(lambda: load_settings().work_dir)
queue = JobQueue(store, monitor)
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
LOG_NAMES = ("render", "upscale", "cuts", "interpolate", "encode")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    monitor.start()
    queue.start()
    yield
    queue.shutdown()


app = FastAPI(title="Render Studio", lifespan=lifespan)


@app.middleware("http")
async def local_only(request: Request, call_next):
    """Only this PC may talk to the server, and changes need our header, so other websites can't trigger jobs."""
    if (request.headers.get("host") or "").rsplit(":", 1)[0] not in LOCAL_HOSTS:
        return JSONResponse({"detail": "Render Studio only accepts requests from this PC."}, status_code=403)
    if request.method not in ("GET", "HEAD") and request.headers.get("x-render-studio") != "1":
        return JSONResponse({"detail": "Missing X-Render-Studio header."}, status_code=403)
    return await call_next(request)


def _job_or_404(job_id: str) -> Job:
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    return job


def _blend(path: str) -> dict:
    try:
        return inspect_blend(path, load_settings().blender_exe)
    except BlendError as e:
        raise HTTPException(400, str(e)) from None


# ---------- settings, system, dialogs ----------

@app.get("/api/settings")
def get_settings():
    s = load_settings()
    return {**s.model_dump(), "detected_blender": detect_blender(),
            "tools": {"realesrgan": REALESRGAN.is_file(), "rife": RIFE.is_file()}}


@app.put("/api/settings")
def put_settings(body: AppSettings):
    if not Path(body.blender_exe).is_file():
        raise HTTPException(400, f"Blender wasn't found at {body.blender_exe}")
    save_settings(body)
    return get_settings()


@app.get("/api/system")
def system():
    return monitor.snapshot


class DialogRequest(BaseModel):
    kind: Literal["blend", "folder", "exe"]
    initial: str | None = None


@app.post("/api/dialog")
def dialog(body: DialogRequest):
    titles = {"blend": "Choose a Blender file", "folder": "Choose a folder", "exe": "Find blender.exe"}
    try:
        return {"path": dialogs.pick(body.kind, titles[body.kind], body.initial)}
    except Exception as e:
        raise HTTPException(500, str(e)) from None


class OpenRequest(BaseModel):
    path: str
    reveal: bool = False  # True = open Explorer with the file selected


@app.post("/api/open")
def open_path(body: OpenRequest):
    path = Path(body.path)
    if not path.exists():
        raise HTTPException(404, f"Not found: {path}")
    if body.reveal:
        subprocess.Popen(["explorer", "/select,", str(path)])
    else:
        os.startfile(path)
    return {"ok": True}


# ---------- blend files, templates, estimates ----------

@app.get("/api/blend")
def blend_info(path: str):
    return _blend(path)


class RepairRequest(BaseModel):
    path: str
    search_dir: str | None = None  # folder to search for missing files (optional)


@app.post("/api/blend/repair")
def blend_repair(body: RepairRequest):
    try:
        return repair_blend(body.path, load_settings().blender_exe, body.search_dir)
    except BlendError as e:
        raise HTTPException(400, str(e)) from None


@app.get("/api/templates")
def list_templates():
    return templates.list_templates()


class NewTemplate(BaseModel):
    name: str
    description: str = ""
    render: RenderSettings
    enhance: EnhanceSettings


@app.post("/api/templates")
def create_template(body: NewTemplate):
    if not body.name.strip():
        raise HTTPException(400, "Give the template a name.")
    return templates.save_template(body.name, body.description, body.render, body.enhance)


@app.delete("/api/templates/{template_id}")
def remove_template(template_id: str):
    if not templates.delete_template(template_id):
        raise HTTPException(404, "Only your own templates can be deleted.")
    return {"ok": True}


@app.post("/api/estimate")
def estimate(spec: JobSpec):
    blend = _blend(spec.blend_file)
    try:
        plan = make_plan(spec, blend)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    steps = job_estimates(spec, plan, store.history())
    disk = monitor.snapshot.get("disk") or {}
    return {"plan": plan.as_dict(), "steps": steps, "total": sum(steps.values()),
            "disk_needed_gb": disk_needed_gb(plan), "disk_free_gb": disk.get("free_gb")}


# ---------- jobs ----------

def _create_job(spec: JobSpec) -> Job:
    settings = load_settings()
    blend = _blend(spec.blend_file)
    errors = check_errors(blend)
    if errors and not spec.ignore_check_errors:
        raise HTTPException(400, "The file check found problems that will make the render fail: "
                                 + "; ".join(e["title"] for e in errors) + ". Repair the file, or choose 'Render anyway'.")
    try:
        plan = make_plan(spec, blend)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    if not spec.output.folder.strip():
        raise HTTPException(400, "Choose an output folder.")
    if plan.upscale and not REALESRGAN.is_file():
        raise HTTPException(400, "Real-ESRGAN is missing from the tools folder. Run scripts\\fetch_tools.py.")
    if plan.interpolate and not RIFE.is_file():
        raise HTTPException(400, "RIFE is missing from the tools folder. Run scripts\\fetch_tools.py.")
    job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    steps = build_steps(spec, plan)
    est = job_estimates(spec, plan, store.history())
    for step in steps:
        step.estimate = est.get(step.key)
    job = Job(id=job_id, name=spec.output.filename, spec=spec, blend=blend, plan=plan.as_dict(),
              created_at=time.time(), steps=steps, work_dir=str(Path(settings.work_dir) / job_id),
              eta=sum(est.values()))
    queue.submit(job)
    return job


@app.get("/api/jobs")
def list_jobs(scope: Literal["queue", "history"] = "queue"):
    return store.queue() if scope == "queue" else store.history()


@app.post("/api/jobs")
def create_job(spec: JobSpec):
    return _create_job(spec)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    return _job_or_404(job_id)


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    queue.cancel(_job_or_404(job_id))
    return {"ok": True}


@app.post("/api/jobs/{job_id}/resume")
def resume_job(job_id: str):
    try:
        queue.resume(_job_or_404(job_id))
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return {"ok": True}


@app.post("/api/jobs/{job_id}/rerun")
def rerun_job(job_id: str):
    return _create_job(_job_or_404(job_id).spec)


class MoveRequest(BaseModel):
    direction: Literal[-1, 1]


@app.post("/api/jobs/{job_id}/move")
def move_job(job_id: str, body: MoveRequest):
    queue.move(_job_or_404(job_id), body.direction)
    return {"ok": True}


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    if _job_or_404(job_id).status == "running":
        raise HTTPException(409, "Cancel the job before deleting it.")
    store.delete(job_id)
    return {"ok": True}


@app.get("/api/jobs/{job_id}/logs")
def job_logs(job_id: str):
    _job_or_404(job_id)
    folder = store.job_dir(job_id) / "logs"
    found = {p.stem for p in folder.glob("*.txt")} if folder.is_dir() else set()
    order = [n for n in LOG_NAMES if n in found]  # pipeline order, then the exports
    return order + sorted(n for n in found if n.startswith("export_"))


@app.get("/api/jobs/{job_id}/logs/{name}", response_class=PlainTextResponse)
def job_log(job_id: str, name: str, lines: int = 400):
    if name not in LOG_NAMES and not re.fullmatch(r"export_[a-z0-9_]+", name):
        raise HTTPException(404, "Unknown log.")
    path = store.job_dir(_job_or_404(job_id).id) / "logs" / f"{name}.txt"
    if not path.is_file():
        raise HTTPException(404, "This step has no log yet.")
    return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])


@app.get("/api/jobs/{job_id}/preview")
def job_preview(job_id: str):
    """The newest finished frame of a job (live preview), or its thumbnail once the job is done.
    Only files inside the job's own folders are ever served."""
    job = _job_or_404(job_id)
    allowed = [Path(job.work_dir).resolve(), store.job_dir(job_id).resolve()]
    candidates = [Path(job.stats["preview"]["path"])] if job.stats.get("preview") else []
    candidates.append(store.job_dir(job_id) / "poster.png")
    for candidate in candidates:
        path = candidate.resolve()
        if path.suffix == ".png" and path.is_file() and any(folder in path.parents for folder in allowed):
            return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store"})
    raise HTTPException(404, "No preview yet.")


@app.get("/api/exports")
def export_presets():
    return {"presets": exports.as_dicts(), "platform_max_fps": exports.PLATFORM_MAX_FPS}


# ---------- live updates ----------

@app.websocket("/api/ws")
async def live(ws: WebSocket):
    origin = ws.headers.get("origin") or ""
    if origin and not any(origin.startswith(f"http://{h}") for h in LOCAL_HOSTS):
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        while True:
            await ws.send_json({
                "system": monitor.snapshot,
                "queue": [j.model_dump() for j in store.queue()],
                "version": store.version,
                "list_version": store.list_version,
            })
            await asyncio.sleep(1)
    except (WebSocketDisconnect, RuntimeError):
        pass


# ---------- the React page (after `pnpm build`) ----------

if FRONTEND_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        file = (FRONTEND_DIST / path).resolve()
        if path and file.is_file() and FRONTEND_DIST.resolve() in file.parents:
            return FileResponse(file)
        return FileResponse(FRONTEND_DIST / "index.html")
