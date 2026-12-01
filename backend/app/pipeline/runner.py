"""Runs one job: render -> upscale -> smooth motion -> MP4 -> save.

Every step can resume: finished frames are kept, so pressing Resume after a crash,
a cancel or closing the app continues instead of starting over.
"""

import json
import os
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

import psutil

from ..blend import check_errors, inspect_blend
from ..config import BLENDER_SCRIPTS, REALESRGAN, RIFE, RIFE_MODEL, AppSettings
from ..models import Job, Step
from .estimate import BLUR_COST, render_signature
from .plan import UPSCALE_MODELS, Plan, cut_indices, fps_overrides, render_overrides, rife_cut_fixes

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CRASH_CODES = {
    3221225477: "it crashed (memory access violation)",
    3221225725: "it crashed (stack overflow)",
    3221226505: "it crashed (internal error)",
    3221225495: "it ran out of memory",
}
TOOL_NAMES = {"blender": "Blender", "realesrgan": "Real-ESRGAN", "rife": "RIFE"}
MIN_ITEMS_TO_LEARN = 100  # short test renders are mostly start-up time: don't learn speeds from them
LOW_RAM_GB = 0.8


class Cancelled(Exception):
    pass


class StepFailed(Exception):
    pass


def png_ok(path: Path) -> bool:
    """True if a PNG was written completely (it ends with the IEND chunk)."""
    try:
        if path.stat().st_size < 64:
            return False
        with open(path, "rb") as f:
            f.seek(-12, 2)
            return f.read()[4:8] == b"IEND"
    except OSError:
        return False


def newest_frame(folder: Path) -> Path | None:
    """The most recently finished PNG in a folder (skips one that's still being written)."""
    try:
        entries = sorted((e for e in os.scandir(folder) if e.name.endswith(".png")),
                         key=lambda e: e.stat().st_mtime_ns, reverse=True)
    except OSError:
        return None
    for entry in entries[:3]:
        if png_ok(Path(entry.path)):
            return Path(entry.path)
    return None


def frame_number(path: Path) -> int:
    return int(re.sub(r"\D", "", path.stem) or 0)


def safe_filename(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "video"


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(2, 10000):
        candidate = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not candidate.exists():
            return candidate
    raise StepFailed(f"Too many files named {path.name}")


def kill_tree(proc: subprocess.Popen) -> None:
    try:
        for child in psutil.Process(proc.pid).children(recursive=True):
            child.kill()
    except psutil.Error:
        pass
    proc.kill()
    proc.wait()


class JobRunner:
    def __init__(self, job: Job, store, settings: AppSettings, monitor):
        self.job, self.store, self.settings, self.monitor = job, store, settings, monitor
        self.spec = job.spec
        self.plan = Plan(**{k: v for k, v in job.plan.items() if k != "duration"})
        self.work = Path(job.work_dir)
        self.logs = store.job_dir(job.id) / "logs"
        self.frames_dir = self.work / "frames"
        self.up_dir = self.work / f"up{self.spec.enhance.scale}x"
        self.smooth_dir = self.work / "smooth"
        self.video_tmp = self.work / "video.mp4"
        p = self.plan
        self.frame_names = [f"frame_{n:04d}.png" for n in range(p.frame_start, p.frame_end + 1, p.frame_step)]
        self.cancel_event = threading.Event()
        self.shutting_down = False  # True when the app itself is closing (job becomes "interrupted", not "cancelled")
        self._log_path: Path | None = None
        self._log_offset = 0
        self._reset_rate()

    # ---------- public ----------

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        job = self.job
        run_start = time.time()
        job.status, job.error, job.finished_at, job.warnings = "running", None, None, []
        job.started_at = job.started_at or run_start
        job.stats["run_started_at"] = run_start
        self.store.save(job, structural=True)
        step = None
        try:
            self._preflight()
            for step in job.steps:
                if step.status == "done":
                    continue
                self._begin(step)
                handler = self._step_export if step.key.startswith("export_") else getattr(self, f"_step_{step.key}")
                handler(step)
                self._end(step)
            job.status = "done"
        except Cancelled:
            if self.shutting_down:
                job.status = "interrupted"
                job.error = "Render Studio was closed while this job was running. Press Resume to continue."
            else:
                job.status = "cancelled"
            if step:
                step.status = "pending" if self.shutting_down else "cancelled"
        except Exception as exc:  # anything else ends the job with a readable message
            job.status = "failed"
            job.error = str(exc) or exc.__class__.__name__
            if step:
                step.status = "failed"
        finally:
            for s in job.steps:
                s.eta = None
                if s.status == "running":
                    s.status = "pending"
            job.eta = None
            job.finished_at = time.time()
            job.stats["active_seconds"] = job.stats.get("active_seconds", 0) + (job.finished_at - run_start)
            self.store.save(job, structural=True)

    # ---------- bookkeeping ----------

    def _preflight(self) -> None:
        if not Path(self.spec.blend_file).is_file():
            raise StepFailed(f"The .blend file is missing: {self.spec.blend_file}")
        if not Path(self.settings.blender_exe).is_file():
            raise StepFailed("Blender wasn't found. Set its location in Settings.")
        # Check the file again: it may have changed while the job waited in the queue (instant if it didn't).
        errors = check_errors(inspect_blend(self.spec.blend_file, self.settings.blender_exe))
        if errors and not self.spec.ignore_check_errors:
            raise StepFailed("The file check found problems that will make the render fail: "
                             + "; ".join(e["title"] for e in errors)
                             + ". Repair the file on the Create page, or run it with 'Render anyway'.")
        if not self.work.exists():  # nothing left from an earlier run: every step must run again
            for s in self.job.steps:
                s.status = "pending"
        self.work.mkdir(parents=True, exist_ok=True)
        self.logs.mkdir(parents=True, exist_ok=True)
        snap = self.monitor.snapshot
        if snap.get("other_blenders"):
            self._warn("Blender is open in another window. Close it for faster, more reliable renders.")
        if snap.get("ram_free_gb") is not None and snap["ram_free_gb"] < 4:
            self._warn(f"Only {snap['ram_free_gb']:.1f} GB of RAM is free. Close other apps (browser tabs, games) "
                       "so Windows doesn't start swapping to disk.")

    def _warn(self, text: str) -> None:
        if text not in self.job.warnings:
            self.job.warnings.append(text)

    def _begin(self, step: Step) -> None:
        step.status, step.started_at, step.finished_at = "running", time.time(), None
        step.done, step.detail, step.eta = 0, "", step.estimate
        self._reset_rate()
        self.store.save(self.job)

    def _end(self, step: Step) -> None:
        step.status, step.finished_at, step.eta = "done", time.time(), 0
        step.done = step.total
        self.job.stats.setdefault("durations", {})[step.key] = step.finished_at - step.started_at
        self.store.save(self.job)

    def _reset_rate(self) -> None:
        self._last_done: int | None = None
        self._rate_start: tuple[float, int] | None = None
        self.rate: float | None = None  # measured seconds per item in this step
        self.first_item_at: float | None = None

    def _progress(self, step: Step, done: int) -> None:
        now = time.time()
        if self._rate_start is None and self._last_done is not None and done > self._last_done:
            self._rate_start = (now, done)  # measure from the first finished item, so warm-up isn't counted
            self.first_item_at = now
        self._last_done = done
        step.done = done
        if self._rate_start and done > self._rate_start[1]:
            t0, d0 = self._rate_start
            self.rate = (now - t0) / (done - d0)
            step.eta = self.rate * max(0, step.total - done)
        elif step.estimate is not None and step.started_at:
            step.eta = max(0.0, step.estimate - (now - step.started_at))
        later = self.job.steps[self.job.steps.index(step) + 1:]
        self.job.eta = (step.eta or 0) + sum(s.estimate or 0 for s in later if s.status == "pending")
        self._watch_resources()
        self.store.touch(self.job)

    def _learn(self, key: str, value: float | None, items: int) -> None:
        """Remember a measured speed for future time estimates (see estimate.py)."""
        if value and items >= MIN_ITEMS_TO_LEARN:
            self.job.stats.setdefault("rates", {})[key] = value

    def _set_preview(self, path: Path | None, label: str) -> None:
        """Remember the newest finished frame so the page can show it (/api/jobs/<id>/preview)."""
        if path is not None:
            self.job.stats["preview"] = {"path": str(path), "label": label, "key": f"{path.name}|{label}"}

    def _watch_resources(self) -> None:
        snap, stats = self.monitor.snapshot, self.job.stats
        gpu = snap.get("gpu") or {}
        if gpu.get("mem_used_mb") is not None:
            stats["peak_vram_mb"] = max(stats.get("peak_vram_mb", 0), gpu["mem_used_mb"])
        free = snap.get("ram_free_gb")
        if free is not None:
            stats["min_free_ram_gb"] = min(stats.get("min_free_ram_gb", free), free)
            if free < LOW_RAM_GB:
                self._warn("RAM is almost full, so Windows is swapping to disk and the job slows down. "
                           "Close other apps, or use a template with lower settings.")

    # ---------- running tools ----------

    def _run(self, step: Step, cmd: list, log_name: str, progress: Callable[[], int], cwd: Path | None = None) -> None:
        """Start a tool, report progress every second, stop it if the job is cancelled."""
        log_path = self.logs / f"{log_name}.txt"
        with open(log_path, "a", encoding="utf-8", errors="replace") as log:
            log.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')}  {subprocess.list2cmdline([str(c) for c in cmd])}\n")
        self._log_path, self._log_offset = log_path, log_path.stat().st_size
        with open(log_path, "ab") as log:
            proc = subprocess.Popen([str(c) for c in cmd], stdout=log, stderr=subprocess.STDOUT,
                                    cwd=cwd, creationflags=NO_WINDOW)
        self.monitor.own_pids.add(proc.pid)
        self.job.stats["pid"] = proc.pid  # lets the next start stop it if the app is closed mid-step
        self.store.save(self.job)
        try:
            while True:
                code = proc.poll()
                self._progress(step, progress())
                if code is not None:
                    break
                if self.cancel_event.wait(1.0):
                    kill_tree(proc)
                    raise Cancelled()
        finally:
            self.monitor.own_pids.discard(proc.pid)
            self.job.stats.pop("pid", None)
        if code != 0:
            raise StepFailed(self._failure(cmd[0], code, log_path))

    def _log_tail(self, size: int = 4096) -> str:
        """Text the running tool wrote since it started (last `size` bytes)."""
        if not self._log_path:
            return ""
        with open(self._log_path, "rb") as f:
            end = f.seek(0, 2)
            f.seek(max(self._log_offset, end - size))
            return f.read().decode("utf-8", errors="replace")

    def _failure(self, exe, code: int, log_path: Path) -> str:
        tool = TOOL_NAMES.get(Path(str(exe)).stem.split("-")[0].lower(), Path(str(exe)).stem)
        reason = CRASH_CODES.get(code & 0xFFFFFFFF, f"exit code {code}")
        lines = [ln.strip() for ln in self._log_tail(20000).splitlines() if ln.strip()]
        errors = [ln for ln in lines if re.search(r"error|traceback|exception|failed|invalid", ln, re.I)]
        detail = "\n".join((errors or lines)[-6:])
        return f"{tool} stopped: {reason}.\n{detail}\nFull log: {log_path}"

    def _blender(self, *args) -> list:
        return [self.settings.blender_exe, "-b", "--factory-startup", *args]

    # ---------- steps ----------

    def _step_render(self, step: Step) -> None:
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        for name in os.listdir(self.frames_dir):  # half-written by a crash: render again
            if not png_ok(self.frames_dir / name):
                (self.frames_dir / name).unlink()
        wanted = set(self.frame_names)
        already = len(wanted.intersection(os.listdir(self.frames_dir)))

        def count() -> int:
            n = len(wanted.intersection(os.listdir(self.frames_dir)))
            if n > already:
                step.detail = ""  # first new frame is out: warm-up is over
                latest = newest_frame(self.frames_dir)
                self._set_preview(latest, f"Rendered frame {frame_number(latest)}" if latest else "")
            return n

        if already == len(wanted):
            return
        job_file = self.work / "render_job.json"
        job_file.write_text(json.dumps({
            "settings": render_overrides(self.spec.render, self.plan.engine) | fps_overrides(self.plan),
            "frame_start": self.plan.frame_start, "frame_end": self.plan.frame_end,
            "frame_step": self.plan.frame_step, "output_dir": str(self.frames_dir),
        }, indent=1), encoding="utf-8")
        step.detail = "Opening the .blend file and preparing shaders (usually 30-60 seconds)"
        if already:
            step.detail = f"Resuming with {already} frames already done. " + step.detail
        cmd = self._blender("--gpu-backend", self.spec.render.backend, "--python-exit-code", "1",
                            self.spec.blend_file, "--python", BLENDER_SCRIPTS / "render_job.py", "-a", "--", job_file)
        self._run(step, cmd, "render", count)

        missing = [n for n in self.frame_names if not png_ok(self.frames_dir / n)]
        if missing:
            raise StepFailed(f"Blender finished but {len(missing)} frames are missing (first: {missing[0]}). "
                             "Press Resume to render them.")
        rendered = len(self.frame_names) - already
        if self.rate and rendered >= MIN_ITEMS_TO_LEARN:
            self._learn("render", self.rate, rendered)
            self.job.stats["render_signature"] = render_signature(self.spec, self.plan)
            if not already and self.first_item_at:
                self.job.stats["warmup"] = self.first_item_at - step.started_at

    def _step_upscale(self, step: Step) -> None:
        if not REALESRGAN.is_file():
            raise StepFailed(f"Real-ESRGAN is missing ({REALESRGAN}). Run scripts\\fetch_tools.py.")
        model = UPSCALE_MODELS[self.spec.enhance.model][0]
        self.up_dir.mkdir(parents=True, exist_ok=True)
        for name in os.listdir(self.up_dir):
            if not png_ok(self.up_dir / name):
                (self.up_dir / name).unlink()
        missing = [n for n in self.frame_names if not (self.up_dir / n).exists()]
        if not missing:
            return
        # Real-ESRGAN does a whole folder, so give it a folder with only the frames still to do
        # (hard links: no extra disk space).
        todo = self.work / "up_todo"
        shutil.rmtree(todo, ignore_errors=True)
        todo.mkdir()
        for name in missing:
            try:
                os.link(self.frames_dir / name, todo / name)
            except OSError:
                shutil.copy2(self.frames_dir / name, todo / name)
        if len(missing) < len(self.frame_names):
            step.detail = f"Resuming with {len(self.frame_names) - len(missing)} frames already done"
        wanted = set(self.frame_names)

        def count() -> int:
            latest = newest_frame(self.up_dir)
            if latest:
                self._set_preview(latest, f"Upscaled frame {frame_number(latest)}")
            return len(wanted.intersection(os.listdir(self.up_dir)))

        cmd = [REALESRGAN, "-i", todo, "-o", self.up_dir, "-n", model, "-s", self.spec.enhance.scale, "-f", "png"]
        self._run(step, cmd, "upscale", count, cwd=REALESRGAN.parent)
        shutil.rmtree(todo, ignore_errors=True)

        bad = [n for n in self.frame_names if not png_ok(self.up_dir / n)]
        if bad:
            raise StepFailed(f"Real-ESRGAN finished but {len(bad)} frames are missing or broken. Press Resume.")
        if self.rate:
            out_mp = self.plan.out_width * self.plan.out_height / 1e6
            self._learn(f"upscale:{self.spec.enhance.model}", self.rate / out_mp, len(missing))

    def _step_interpolate(self, step: Step) -> None:
        if not RIFE.is_file():
            raise StepFailed(f"RIFE is missing ({RIFE}). Run scripts\\fetch_tools.py.")
        src_dir = self.up_dir if self.plan.upscale else self.frames_dir
        sources = [src_dir / n for n in self.frame_names]
        cuts = self._find_cuts(step) if self.spec.enhance.fix_cuts else set()

        shutil.rmtree(self.smooth_dir, ignore_errors=True)
        self.smooth_dir.mkdir(parents=True)
        step.detail = "Creating in-between frames"
        self._reset_rate()
        cmd = [RIFE, "-i", src_dir, "-o", self.smooth_dir, "-m", RIFE_MODEL, "-n", self.plan.out_frames, "-f", "%08d.png"]

        def count() -> int:
            latest = newest_frame(self.smooth_dir)
            if latest:
                self._set_preview(latest, f"Smooth-motion frame {frame_number(latest)} of {self.plan.out_frames}")
            return len(os.listdir(self.smooth_dir))

        self._run(step, cmd, "interpolate", count, cwd=RIFE.parent)
        if len(os.listdir(self.smooth_dir)) != self.plan.out_frames:
            raise StepFailed("RIFE finished but some in-between frames are missing. Press Resume.")
        if self.rate:
            out_mp = self.plan.out_width * self.plan.out_height / 1e6
            self._learn("interpolate", self.rate / out_mp, self.plan.out_frames)

        fixes = rife_cut_fixes(cuts, len(sources), self.plan.out_frames)
        for out_index, src_index in fixes.items():
            shutil.copyfile(sources[src_index], self.smooth_dir / f"{out_index + 1:08d}.png")
        step.detail = (f"{len(cuts)} camera cuts kept sharp ({len(fixes)} blended frames replaced)"
                       if cuts else "No camera cuts found")

    def _find_cuts(self, step: Step) -> set[int]:
        """Positions where frame i and i+1 are different shots: detected from the images,
        plus the camera switches recorded in the .blend."""
        cache = self.work / "cuts.json"
        data = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
        if data.get("count") != len(self.frame_names):
            job_file = self.work / "cuts_job.json"
            job_file.write_text(json.dumps({"files": [str(self.frames_dir / n) for n in self.frame_names],
                                            "output": str(cache)}), encoding="utf-8")
            started = time.time()
            step.detail = "Finding camera cuts"

            def progress() -> int:
                found = re.findall(r"RS CUTS (\d+)/(\d+)", self._log_tail())
                if found:
                    step.detail = f"Finding camera cuts ({found[-1][0]}/{found[-1][1]} frames checked)"
                return 0

            self._run(step, self._blender("--python-exit-code", "1", "--python",
                                          BLENDER_SCRIPTS / "find_cuts.py", "--", job_file), "cuts", progress)
            data = json.loads(cache.read_text(encoding="utf-8"))
            self._learn("cuts", (time.time() - started) / len(self.frame_names), len(self.frame_names))
        cuts = set(data["cuts"]) | cut_indices(self.job.blend.get("camera_cuts", []), self.plan)
        self.job.stats["camera_cuts"] = sorted(self.plan.frame_start + i * self.plan.frame_step + 1 for i in cuts)
        return cuts

    def _final_frames(self) -> tuple[Path, list[str]]:
        """Folder and file names of the frames that go into the videos (after upscaling / smooth motion)."""
        if self.plan.interpolate:
            return self.smooth_dir, sorted(os.listdir(self.smooth_dir))
        return (self.up_dir if self.plan.upscale else self.frames_dir), self.frame_names

    def _export_file(self, preset: str) -> Path:
        return self.work / f"export_{preset}.mp4"

    def _step_export(self, step: Step) -> None:
        preset = step.key[len("export_"):]
        export = next(e for e in self.plan.exports if e["preset"] == preset)
        self._make_video(step, self._export_file(preset), export, step.key)

    def _step_encode(self, step: Step) -> None:  # jobs made before exports existed
        self._make_video(step, self.video_tmp, None, "encode")

    def _make_video(self, step: Step, output: Path, export: dict | None, log_name: str) -> None:
        src_dir, files = self._final_frames()
        output.unlink(missing_ok=True)
        job = {"frames_dir": str(src_dir), "files": files, "fps": self.plan.out_fps,
               "fps_base": self.plan.out_fps_base, "output": str(output), "quality": self.spec.output.quality}
        if export:
            job |= {"width": export["width"], "height": export["height"], "fit": export["fit"]}
        job_file = self.work / f"{log_name}_job.json"
        job_file.write_text(json.dumps(job), encoding="utf-8")
        name = export["name"] if export and export["preset"] != "original" else "MP4"

        def progress() -> int:
            found = re.findall(r"Video append frame (\d+)", self._log_tail())
            n = int(found[-1]) if found else 0
            if n:
                self._set_preview(src_dir / files[min(n, len(files)) - 1], f"Making {name}: frame {n} of {len(files)}")
            return n

        self._run(step, self._blender("--python-exit-code", "1", "--python", BLENDER_SCRIPTS / "make_video.py",
                                      "--", job_file), log_name, progress)
        if not output.is_file() or output.stat().st_size == 0:
            raise StepFailed("Blender finished but no MP4 was written. Check the log.")
        if self.rate:
            cost = BLUR_COST if export and export["fit"] == "blur" else 1.0
            self._learn("export", self.rate / cost, len(files))  # seconds per frame, any export size

    def _save_poster(self) -> None:
        """Keep one rendered frame (a third of the way in) as the job's thumbnail in History."""
        names = [n for n in self.frame_names if (self.frames_dir / n).is_file()]
        if names:
            shutil.copyfile(self.frames_dir / names[len(names) // 3], self.store.job_dir(self.job.id) / "poster.png")

    def _step_finish(self, step: Step) -> None:
        out_dir = Path(self.spec.output.folder)
        out_dir.mkdir(parents=True, exist_ok=True)
        base = safe_filename(self.spec.output.filename)
        made = [("original", "As rendered", "", self.video_tmp)] if self.video_tmp.is_file() else []  # older jobs
        made += [(e["preset"], e["name"], e["suffix"], self._export_file(e["preset"])) for e in self.plan.exports]
        outputs = []
        for preset, name, suffix, tmp in made:
            final = unique_path(out_dir / f"{base}{'_' + suffix if suffix else ''}.mp4")
            shutil.move(str(tmp), final)
            outputs.append({"preset": preset, "name": name, "path": str(final)})
        self.job.outputs = outputs
        self.job.output_file = outputs[0]["path"] if outputs else None
        self._save_poster()
        if self.spec.output.keep_frames:
            kept = unique_path(out_dir / f"{base}_frames")
            shutil.move(str(self.work), kept)
            self.job.stats["frames_dir"] = str(kept)
        else:
            shutil.rmtree(self.work, ignore_errors=True)
        self._progress(step, 1)
