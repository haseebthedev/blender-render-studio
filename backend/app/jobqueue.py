"""Runs queued jobs one at a time (one render already uses most of the RAM and graphics memory)."""

import threading
import time
import traceback

from .config import load_settings
from .models import Job
from .pipeline.runner import JobRunner
from .store import JobStore
from .system import SystemMonitor

RESUMABLE = ("failed", "cancelled", "interrupted")


class JobQueue:
    def __init__(self, store: JobStore, monitor: SystemMonitor):
        self.store, self.monitor = store, monitor
        self.runner: JobRunner | None = None
        self._stopping = False
        self._wake = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="job-queue", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def _loop(self) -> None:
        while not self._stopping:
            job = self.store.next_queued()
            if job is None:
                self._wake.wait(2)
                self._wake.clear()
                continue
            self.runner = JobRunner(job, self.store, load_settings(), self.monitor)
            try:
                self.runner.run()
            except Exception:  # never let one broken job stop the queue
                job.status, job.error = "failed", traceback.format_exc(limit=3)
                job.finished_at = time.time()
                self.store.save(job, structural=True)
            finally:
                self.runner = None

    def shutdown(self) -> None:
        """The app is closing: start no new jobs, stop the running tool, mark its job interrupted (resumable)."""
        self._stopping = True
        runner = self.runner
        if runner:
            runner.shutting_down = True
            runner.cancel()
            deadline = time.time() + 10
            while self.runner is runner and time.time() < deadline:
                time.sleep(0.1)

    def submit(self, job: Job) -> None:
        job.order = self.store.max_order() + 1
        self.store.add(job)
        self._wake.set()

    def cancel(self, job: Job) -> None:
        if self.runner and self.runner.job.id == job.id:
            self.runner.cancel()
        elif job.status == "queued":
            job.status, job.finished_at = "cancelled", time.time()
            self.store.save(job, structural=True)

    def resume(self, job: Job) -> None:
        if job.status not in RESUMABLE:
            raise ValueError(f"Only failed, cancelled or interrupted jobs can be resumed (this one is {job.status}).")
        job.status, job.error, job.finished_at = "queued", None, None
        job.order = self.store.max_order() + 1
        for step in job.steps:
            if step.status != "done":
                step.status, step.eta, step.detail = "pending", None, ""
        self.store.save(job, structural=True)
        self._wake.set()

    def move(self, job: Job, direction: int) -> None:
        """direction -1 = earlier, +1 = later in the queue."""
        waiting = [j for j in self.store.queue() if j.status == "queued"]
        if job not in waiting:
            return
        i = waiting.index(job)
        j = i + direction
        if 0 <= j < len(waiting):
            other = waiting[j]
            job.order, other.order = other.order, job.order
            self.store.save(job, structural=True)
            self.store.save(other, structural=True)
