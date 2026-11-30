"""Keeps every job in memory and saves each one to data/jobs/<id>/job.json."""

import shutil
import threading
import time
from pathlib import Path

import psutil

from .config import JOBS_DIR
from .models import Job

ACTIVE = ("running", "queued")
OUR_TOOLS = {"blender.exe", "realesrgan-ncnn-vulkan.exe", "rife-ncnn-vulkan.exe"}


def _stop_leftover(pid: int | None, run_started_at: float) -> None:
    """If the app was closed mid-step, the tool it started may still be running: stop it,
    so a resumed job doesn't render alongside it. Only touches the exact process the job
    started (same PID, one of our tools, started after the job's run began)."""
    if not pid:
        return
    try:
        proc = psutil.Process(pid)
        if proc.name().lower() in OUR_TOOLS and proc.create_time() >= run_started_at - 5:
            for child in proc.children(recursive=True):
                child.kill()
            proc.kill()
    except psutil.Error:
        pass


class JobStore:
    def __init__(self):
        self._jobs: dict[str, Job] = {}
        self.lock = threading.RLock()
        self.version = 0  # bumps on every change, including progress
        self.list_version = 0  # bumps when jobs are added/removed or change status
        self._saved_at: dict[str, float] = {}
        self._load()

    def job_dir(self, job_id: str) -> Path:
        return JOBS_DIR / job_id

    def _load(self) -> None:
        for file in JOBS_DIR.glob("*/job.json"):
            try:
                job = Job.model_validate_json(file.read_text(encoding="utf-8"))
            except Exception:
                continue
            if job.status == "running":  # the app was closed mid-job
                _stop_leftover(job.stats.pop("pid", None), job.stats.get("run_started_at", 0))
                job.status = "interrupted"
                job.error = "Render Studio was closed while this job was running. Press Resume to continue."
                job.eta = None
                for step in job.steps:
                    if step.status == "running":
                        step.status, step.eta = "pending", None
                self._write(job)
            self._jobs[job.id] = job

    def _write(self, job: Job) -> None:
        folder = self.job_dir(job.id)
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / "job.json.tmp"
        tmp.write_text(job.model_dump_json(indent=1), encoding="utf-8")
        tmp.replace(folder / "job.json")
        self._saved_at[job.id] = time.time()

    def save(self, job: Job, structural: bool = False) -> None:
        with self.lock:
            self._write(job)
            self.version += 1
            if structural:
                self.list_version += 1

    def touch(self, job: Job) -> None:
        """Progress changed: tell live clients now, write to disk at most every 5 seconds."""
        with self.lock:
            self.version += 1
            if time.time() - self._saved_at.get(job.id, 0) > 5:
                self._write(job)

    def add(self, job: Job) -> None:
        with self.lock:
            self._jobs[job.id] = job
            self.save(job, structural=True)

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def delete(self, job_id: str) -> None:
        with self.lock:
            job = self._jobs.pop(job_id, None)
            if job:
                shutil.rmtree(job.work_dir, ignore_errors=True)
            shutil.rmtree(self.job_dir(job_id), ignore_errors=True)
            self.list_version += 1
            self.version += 1

    def queue(self) -> list[Job]:
        """The running job first, then waiting jobs in order."""
        with self.lock:
            active = [j for j in self._jobs.values() if j.status in ACTIVE]
        return sorted(active, key=lambda j: (j.status != "running", j.order))

    def history(self) -> list[Job]:
        with self.lock:
            done = [j for j in self._jobs.values() if j.status not in ACTIVE]
        return sorted(done, key=lambda j: j.finished_at or j.created_at, reverse=True)

    def next_queued(self) -> Job | None:
        waiting = [j for j in self.queue() if j.status == "queued"]
        return waiting[0] if waiting else None

    def max_order(self) -> float:
        with self.lock:
            return max((j.order for j in self._jobs.values()), default=0)
