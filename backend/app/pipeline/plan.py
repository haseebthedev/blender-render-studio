"""Turns a job's settings plus the .blend facts into concrete numbers: frames, sizes, FPS and steps.

Frame numbers in a Plan are the frames Blender renders. They only differ from the file's own
frame numbers when the render FPS is changed: Blender's time remapping then renders e.g.
1000 frames at 30 fps for an 800-frame, 24 fps animation, so length and speed stay the same.
"""

import math
from dataclasses import asdict, dataclass, field
from fractions import Fraction

from ..exports import BY_ID as EXPORT_PRESETS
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
    render_fps: float = 0  # FPS Blender renders at (the file's own unless changed)
    fps_map_old: int = 1  # Blender time remapping: new/old = render FPS / file FPS
    fps_map_new: int = 1
    # one MP4 per entry: {"preset", "name", "suffix", "width", "height", "fit"} ("fit" is "none" when the shape matches)
    exports: list[dict] = field(default_factory=list)

    @property
    def retimed(self) -> bool:
        return self.fps_map_old != self.fps_map_new

    @property
    def duration(self) -> float:
        return self.frames / self.src_fps

    def as_dict(self) -> dict:
        return {**asdict(self), "duration": self.duration}


def _round(x: Fraction) -> int:
    return math.floor(x + Fraction(1, 2))


def make_plan(spec: JobSpec, blend: dict) -> Plan:
    """Raises ValueError with a readable message when the settings don't make sense."""
    r, e = spec.render, spec.enhance
    step = max(1, int(blend.get("frame_step") or 1))
    start = blend["frame_start"] if r.frame_start is None else r.frame_start  # in the file's frame numbers
    end = blend["frame_end"] if r.frame_end is None else r.frame_end
    if end < start:
        raise ValueError(f"The last frame ({end}) is before the first frame ({start}).")

    fps_base = blend.get("fps_base") or 1.0
    file_fps = blend["fps"] / fps_base
    map_old = map_new = 1
    if r.fps is not None and abs(r.fps - file_fps) > 0.01:
        ratio = (Fraction(r.fps) * Fraction(fps_base).limit_denominator(10000) / Fraction(blend["fps"])).limit_denominator(900)
        if ratio.numerator > 900:
            raise ValueError(f"Blender can't change {file_fps:g} fps to {r.fps} fps (more than 900x).")
        map_old, map_new = ratio.denominator, ratio.numerator
        render_fps = float(r.fps)
        frames = _round((end - start + 1) * ratio)  # same length in seconds, more or fewer frames
        start, step = _round(start * ratio), 1
        end = start + frames - 1
    else:
        render_fps = file_fps
        frames = (end - start) // step + 1

    if (r.resolution_x is None) != (r.resolution_y is None):
        raise ValueError("Set both the width and the height of the custom size.")
    if r.resolution_x is not None:
        width, height = r.resolution_x, r.resolution_y
    else:
        pct = r.resolution_percent or blend["resolution_percent"]
        width = blend["resolution_x"] * pct // 100  # Blender rounds down the same way
        height = blend["resolution_y"] * pct // 100

    model, scales = UPSCALE_MODELS[e.model]
    if e.scale > 1 and e.scale not in scales:
        raise ValueError(f"The '{e.model}' upscale model only supports {' or '.join(f'{s}x' for s in scales)}.")

    src_fps = render_fps
    interpolate = e.fps is not None and e.fps > src_fps + 0.01
    if e.fps is not None and e.fps < src_fps - 0.01:
        raise ValueError(f"The AI frame rate ({e.fps}) can't be lower than the render's FPS ({src_fps:g}).")
    out_frames = round(frames * e.fps / src_fps) if interpolate else frames
    retimed = map_old != map_new

    samples = r.samples
    if samples is None:
        samples = blend.get("cycles_samples") if blend.get("engine") == "CYCLES" else blend.get("eevee_samples")

    exports = plan_exports(spec, width * e.scale, height * e.scale)

    return Plan(
        frame_start=start, frame_end=end, frame_step=step, frames=frames,
        width=width, height=height, out_width=width * e.scale, out_height=height * e.scale,
        src_fps=src_fps,
        out_fps=e.fps if interpolate else (r.fps if retimed else blend["fps"]),
        out_fps_base=1.0 if interpolate or retimed else fps_base,
        out_frames=out_frames, samples=samples, engine=blend.get("engine", ""),
        upscale=e.scale > 1, interpolate=interpolate,
        render_fps=render_fps, fps_map_old=map_old, fps_map_new=map_new, exports=exports,
    )


def plan_exports(spec: JobSpec, frame_w: int, frame_h: int) -> list[dict]:
    """The MP4s to make from the final frames (frame_w x frame_h)."""
    chosen = spec.output.exports
    if not chosen:
        raise ValueError("Choose at least one export.")
    ids = [ex.preset for ex in chosen]
    if len(set(ids)) != len(ids):
        raise ValueError("Each export can only be chosen once.")
    out = []
    for ex in chosen:
        preset = EXPORT_PRESETS.get(ex.preset)
        if not preset:
            raise ValueError(f"Unknown export '{ex.preset}'.")
        w, h = (preset.width, preset.height) if preset.width else (frame_w, frame_h)
        same_shape = abs(w / h - frame_w / frame_h) < 0.01
        out.append({"preset": preset.id, "name": preset.name, "suffix": preset.suffix,
                    "width": w, "height": h, "fit": "none" if same_shape else ex.fit})
    return out


def render_overrides(r: RenderSettings, engine: str) -> dict:
    """Blender setting paths (relative to the scene) -> values, for render_job.py."""
    cycles = engine == "CYCLES"
    s = {}
    if r.samples is not None:
        s["cycles.samples" if cycles else "eevee.taa_render_samples"] = r.samples
    if r.resolution_x is not None and r.resolution_y is not None:
        s["render.resolution_x"] = r.resolution_x
        s["render.resolution_y"] = r.resolution_y
        s["render.resolution_percentage"] = 100
    elif r.resolution_percent is not None:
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


def fps_overrides(plan: Plan) -> dict:
    """Blender settings for rendering at a different FPS with the same length and speed."""
    if not plan.retimed:
        return {}
    return {"render.fps": round(plan.render_fps), "render.fps_base": 1.0,
            "render.frame_map_old": plan.fps_map_old, "render.frame_map_new": plan.fps_map_new}


def build_steps(spec: JobSpec, plan: Plan) -> list[Step]:
    steps = [Step(key="render", label="Render frames in Blender", total=plan.frames)]
    if plan.upscale:
        steps.append(Step(key="upscale", label=f"Upscale {spec.enhance.scale}x with AI", total=plan.frames))
    if plan.interpolate:
        steps.append(Step(key="interpolate", label=f"Smooth motion to {plan.out_fps} fps", total=plan.out_frames))
    for ex in plan.exports:
        label = "Make the MP4" if ex["preset"] == "original" else f"Export {ex['name']} ({ex['width']}x{ex['height']})"
        steps.append(Step(key=f"export_{ex['preset']}", label=label, total=plan.out_frames))
    steps.append(Step(key="finish", label="Save the video" if len(plan.exports) == 1 else "Save the videos", total=1))
    return steps


def cut_indices(blend_cuts: list[int], plan: Plan) -> set[int]:
    """Camera-switch frames from the .blend -> positions i where frame i and i+1 are different shots."""
    ratio = Fraction(plan.fps_map_new, plan.fps_map_old)
    out = set()
    for frame in blend_cuts:
        first = math.ceil(frame * ratio)  # first rendered frame that shows the new shot
        offset = first - plan.frame_start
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
