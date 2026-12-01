"""Data shapes shared by the API, the job queue and the saved job files."""

from typing import Any, Literal

from pydantic import BaseModel, Field

Quality = Literal["LOSSLESS", "PERC_LOSSLESS", "HIGH", "MEDIUM", "LOW"]
UpscaleModel = Literal["animevideo", "x4plus", "x4plus-anime"]
FitMode = Literal["crop", "blur", "bars"]  # crop to fill / whole picture over a blurred copy / black bars
# render, upscale, interpolate, export_<preset id> (one per export), finish; "encode" in jobs made before exports
StepKey = str
StepStatus = Literal["pending", "running", "done", "failed", "cancelled"]
JobStatus = Literal["queued", "running", "done", "failed", "cancelled", "interrupted"]


class RenderSettings(BaseModel):
    """Changes applied to the .blend in memory before rendering. None = keep the file's own value."""

    samples: int | None = Field(None, ge=1, le=4096)
    resolution_percent: int | None = Field(None, ge=1, le=400)
    resolution_x: int | None = Field(None, ge=16, le=16384)  # custom render size in pixels (set both or neither;
    resolution_y: int | None = Field(None, ge=16, le=16384)  # replaces the file's size and resolution_percent)
    fps: int | None = Field(None, ge=1, le=240)  # Blender renders real frames at this rate (time remapping)
    simplify_subdivision: int | None = Field(None, ge=0, le=6)  # cap on subdivision levels
    shadow_resolution_scale: float | None = Field(None, gt=0, le=1)
    raytracing: bool | None = None
    frame_start: int | None = None
    frame_end: int | None = None
    backend: Literal["vulkan", "opengl"] = "vulkan"
    extra: dict[str, Any] = {}  # any other scene setting, e.g. {"eevee.fast_gi_resolution": "4"}


class EnhanceSettings(BaseModel):
    scale: Literal[1, 2, 3, 4] = 1  # Real-ESRGAN upscale factor, 1 = off
    model: UpscaleModel = "animevideo"
    fps: int | None = Field(None, ge=1, le=240)  # RIFE target FPS, None = same as the render
    fix_cuts: bool = True  # don't let RIFE blend across camera cuts


class ExportSettings(BaseModel):
    preset: str  # id from app/exports.py
    fit: FitMode = "crop"  # when the preset's shape differs from the video's


class OutputSettings(BaseModel):
    folder: str
    filename: str = Field(min_length=1, max_length=150)
    quality: Quality = "HIGH"
    keep_frames: bool = False
    exports: list[ExportSettings] = [ExportSettings(preset="original")]


class JobSpec(BaseModel):
    blend_file: str
    template_id: str | None = None
    template_name: str | None = None
    render: RenderSettings = RenderSettings()
    enhance: EnhanceSettings = EnhanceSettings()
    output: OutputSettings
    ignore_check_errors: bool = False  # "Render anyway" despite problems the file check found


class Template(BaseModel):
    id: str
    name: str
    description: str = ""
    builtin: bool = False
    render: RenderSettings = RenderSettings()
    enhance: EnhanceSettings = EnhanceSettings()


class Step(BaseModel):
    key: StepKey
    label: str
    status: StepStatus = "pending"
    done: int = 0
    total: int = 0
    detail: str = ""
    started_at: float | None = None
    finished_at: float | None = None
    eta: float | None = None  # seconds left in this step (while running)
    estimate: float | None = None  # predicted duration in seconds


class Job(BaseModel):
    id: str
    name: str
    spec: JobSpec
    blend: dict[str, Any]  # facts read from the .blend when the job was created
    plan: dict[str, Any]  # frames, sizes and FPS worked out from spec + blend
    status: JobStatus = "queued"
    order: float = 0
    created_at: float
    started_at: float | None = None
    finished_at: float | None = None
    steps: list[Step] = []
    error: str | None = None
    warnings: list[str] = []
    output_file: str | None = None  # the first video (kept for jobs made before exports)
    outputs: list[dict[str, Any]] = []  # every video made: {"preset", "name", "path"}
    work_dir: str
    eta: float | None = None  # seconds left for the whole job
    stats: dict[str, Any] = {}
