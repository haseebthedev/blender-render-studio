"""Time and disk estimates for a job.

Starts from numbers measured on this PC during setup (RTX 5060 laptop) and switches
to real numbers from the job history once there are finished jobs to learn from.
"""

import json
import statistics

from ..models import Job, JobSpec
from .plan import Plan, render_overrides

RENDER_WARMUP = 35.0  # seconds to open the .blend and prepare shaders before the first frame
# Seconds per frame per megapixel (of the frames being written), measured during setup.
DEFAULT_RATES = {
    "upscale": 0.035,  # Real-ESRGAN animevideo, per output megapixel
    "interpolate": 0.038,  # RIFE v4.6, per output frame megapixel
    "encode": 0.014,  # H.264 MP4, per output frame megapixel
}
CUTS_PER_FRAME = 0.016  # camera cut search, seconds per frame
MODEL_COST = {"animevideo": 1.0, "x4plus": 8.0, "x4plus-anime": 3.0}  # relative to animevideo (guesses)
STEP_OVERHEAD = {"upscale": 2.0, "interpolate": 5.0, "encode": 3.0, "finish": 3.0}
PNG_BYTES_PER_PIXEL = 1.0  # rendered PNGs came out at ~0.9-1.0 bytes per pixel


def render_signature(spec: JobSpec, plan: Plan) -> str:
    """Jobs with the same signature render at the same speed."""
    return json.dumps([spec.blend_file.lower(), render_overrides(spec.render, plan.engine),
                       spec.render.backend, plan.width, plan.height, plan.render_fps], sort_keys=True)


def _learned(history: list[Job], key: str) -> float | None:
    values = [j.stats["rates"][key] for j in history if j.status == "done" and key in j.stats.get("rates", {})]
    return statistics.median(values) if values else None


def guess_render_rate(plan: Plan) -> float:
    """Seconds per frame for a file we have never rendered (fitted to the benchmark: 8-64 EEVEE samples)."""
    samples = plan.samples or 64
    megapixels = plan.width * plan.height / 1e6
    return (0.27 + 0.026 * samples) * (megapixels / 0.553) ** 0.5


def job_estimates(spec: JobSpec, plan: Plan, history: list[Job]) -> dict[str, float]:
    """Predicted seconds for each step of a job."""
    sig = render_signature(spec, plan)
    same = [j.stats for j in history if j.status == "done" and j.stats.get("render_signature") == sig
            and "render" in j.stats.get("rates", {})]
    if same:
        rate = statistics.median(s["rates"]["render"] for s in same)
        warmup = statistics.median(s.get("warmup", RENDER_WARMUP) for s in same)
    else:
        rate, warmup = guess_render_rate(plan), RENDER_WARMUP
    est = {"render": warmup + rate * plan.frames}

    out_mp = plan.out_width * plan.out_height / 1e6
    if plan.upscale:
        key = f"upscale:{spec.enhance.model}"
        per_mp = _learned(history, key) or DEFAULT_RATES["upscale"] * MODEL_COST[spec.enhance.model]
        est["upscale"] = STEP_OVERHEAD["upscale"] + per_mp * out_mp * plan.frames
    if plan.interpolate:
        per_mp = _learned(history, "interpolate") or DEFAULT_RATES["interpolate"]
        cuts = (_learned(history, "cuts") or CUTS_PER_FRAME) * plan.frames + 5 if spec.enhance.fix_cuts else 0
        est["interpolate"] = STEP_OVERHEAD["interpolate"] + cuts + per_mp * out_mp * plan.out_frames
    per_mp = _learned(history, "encode") or DEFAULT_RATES["encode"]
    est["encode"] = STEP_OVERHEAD["encode"] + per_mp * out_mp * plan.out_frames
    est["finish"] = STEP_OVERHEAD["finish"]
    return est


def disk_needed_gb(plan: Plan) -> float:
    """Temporary space for all frames of a job (they are deleted at the end unless kept)."""
    src = plan.width * plan.height
    out = plan.out_width * plan.out_height
    pixels = plan.frames * src
    if plan.upscale:
        pixels += plan.frames * out
    if plan.interpolate:
        pixels += plan.out_frames * out
    pixels += plan.out_frames * out * 0.02  # the MP4 itself
    return pixels * PNG_BYTES_PER_PIXEL / 2**30
