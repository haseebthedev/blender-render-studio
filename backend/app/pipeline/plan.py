"""Turns a job's settings plus the .blend facts into concrete numbers: frames, sizes, FPS and steps."""

from dataclasses import asdict, dataclass

from ..models import JobSpec, RenderSettings, Step

UPSCALE_MODELS = {  # app name -> (Real-ESRGAN model, scales it supports)
    "animevideo": ("realesr-animevideov3", (2, 3, 4)),
    "x4plus": ("realesrgan-x4plus", (4,)),
    "x4plus-anime": ("realesrgan-x4plus-anime", (4,)),
}


@dataclass
class Plan:
    frame_start: int
    frame_end: int
    frame_step: int
    frames: int  # frames Blender renders
    width: int  # render size
    height: int
    out_width: int  # final video size
    out_height: int
    src_fps: float
    out_fps: int | float  # final video FPS (encoder value)
    out_fps_base: float
    out_frames: int  # frames in the final video
    samples: int | None
    engine: str
    upscale: bool
    interpolate: bool

    @property
    def duration(self) -> float:
        return self.frames / self.src_fps

    def as_dict(self) -> dict:
        return {**asdict(self), "duration": self.duration}


def make_plan(spec: JobSpec, blend: dict) -> Plan:
    """Raises ValueError with a readable message when the settings don't make sense."""
    r, e = spec.render, spec.enhance
    step = max(1, int(blend.get("frame_step") or 1))
    start = blend["frame_start"] if r.frame_start is None else r.frame_start
    end = blend["frame_end"] if r.frame_end is None else r.frame_end
    if end < start:
        raise ValueError(f"The last frame ({end}) is before the first frame ({start}).")
    frames = (end - start) // step + 1

    pct = r.resolution_percent or blend["resolution_percent"]
    width = blend["resolution_x"] * pct // 100  # Blender rounds down the same way
    height = blend["resolution_y"] * pct // 100

    model, scales = UPSCALE_MODELS[e.model]
    if e.scale > 1 and e.scale not in scales:
        raise ValueError(f"The '{e.model}' upscale model only supports {' or '.join(f'{s}x' for s in scales)}.")

    src_fps = blend["fps"] / (blend.get("fps_base") or 1.0)
    interpolate = e.fps is not None and e.fps > src_fps + 0.01
    if e.fps is not None and e.fps < src_fps - 0.01:
        raise ValueError(f"Target FPS ({e.fps}) can't be lower than the animation's FPS ({src_fps:g}).")
    out_frames = round(frames * e.fps / src_fps) if interpolate else frames

    samples = r.samples
    if samples is None:
        samples = blend.get("cycles_samples") if blend.get("engine") == "CYCLES" else blend.get("eevee_samples")

    return Plan(
        frame_start=start, frame_end=end, frame_step=step, frames=frames,
        width=width, height=height, out_width=width * e.scale, out_height=height * e.scale,
        src_fps=src_fps,
        out_fps=e.fps if interpolate else blend["fps"],
        out_fps_base=1.0 if interpolate else (blend.get("fps_base") or 1.0),
        out_frames=out_frames, samples=samples, engine=blend.get("engine", ""),
        upscale=e.scale > 1, interpolate=interpolate,
    )


def render_overrides(r: RenderSettings, engine: str) -> dict:
    """Blender setting paths (relative to the scene) -> values, for render_job.py."""
    cycles = engine == "CYCLES"
    s = {}
    if r.samples is not None:
        s["cycles.samples" if cycles else "eevee.taa_render_samples"] = r.samples
    if r.resolution_percent is not None:
        s["render.resolution_percentage"] = r.resolution_percent
    if r.simplify_subdivision is not None:
        s["render.use_simplify"] = True
        s["render.simplify_subdivision_render"] = r.simplify_subdivision
    if r.shadow_resolution_scale is not None and not cycles:
        s["eevee.shadow_resolution_scale"] = r.shadow_resolution_scale
    if r.raytracing is not None and not cycles:
        s["eevee.use_raytracing"] = r.raytracing
    s.update(r.extra)
    return s


def build_steps(spec: JobSpec, plan: Plan) -> list[Step]:
    steps = [Step(key="render", label="Render frames in Blender", total=plan.frames)]
    if plan.upscale:
        steps.append(Step(key="upscale", label=f"Upscale {spec.enhance.scale}x with AI", total=plan.frames))
    if plan.interpolate:
        steps.append(Step(key="interpolate", label=f"Smooth motion to {plan.out_fps} fps", total=plan.out_frames))
    steps.append(Step(key="encode", label="Make the MP4", total=plan.out_frames))
    steps.append(Step(key="finish", label="Save the video", total=1))
    return steps


def cut_indices(blend_cuts: list[int], plan: Plan) -> set[int]:
    """Camera-switch frames from the .blend -> positions i where frame i and i+1 are different shots."""
    out = set()
    for frame in blend_cuts:
        offset = frame - plan.frame_start
        if offset > 0 and offset % plan.frame_step == 0 and offset // plan.frame_step < plan.frames:
            out.add(offset // plan.frame_step - 1)
    return out


def rife_cut_fixes(cuts: set[int], n_in: int, n_out: int) -> dict[int, int]:
    """Which RIFE output frames sit across a camera cut, and which real frame should replace each.

    RIFE places output frame i at source position i * n_in / n_out. An output between
    frame x and x+1 where a cut happens gets a copy of whichever real frame is closer.
    Returns {output index: source index}.
    """
    fixes = {}
    for i in range(n_out):
        pos = i * n_in / n_out
        x0 = int(pos)
        frac = pos - x0
        if frac > 1e-9 and x0 in cuts:
            fixes[i] = x0 if frac < 0.5 else x0 + 1
    return fixes
