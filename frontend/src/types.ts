// Mirrors backend/app/models.py and the API responses.

export type Quality = "LOSSLESS" | "PERC_LOSSLESS" | "HIGH" | "MEDIUM" | "LOW";
export type UpscaleModel = "animevideo" | "x4plus" | "x4plus-anime";
export type Scale = 1 | 2 | 3 | 4;

export interface RenderSettings {
  samples: number | null;
  resolution_percent: number | null;
  resolution_x: number | null; // custom size in pixels (both or neither); replaces resolution_percent
  resolution_y: number | null;
  fps: number | null; // Blender renders real frames at this rate (null = the file's own)
  simplify_subdivision: number | null;
  shadow_resolution_scale: number | null;
  raytracing: boolean | null;
  frame_start: number | null;
  frame_end: number | null;
  backend: "vulkan" | "opengl";
  extra: Record<string, unknown>;
}

export interface EnhanceSettings {
  scale: Scale;
  model: UpscaleModel;
  fps: number | null;
  fix_cuts: boolean;
}

export type FitMode = "crop" | "blur" | "bars"; // crop to fill / whole picture over a blurred copy / black bars

export interface ExportSettings {
  preset: string; // id of an ExportPreset
  fit: FitMode; // used when the preset's shape differs from the video's
}

/** A platform size the frames can be exported to (backend/app/exports.py). */
export interface ExportPreset {
  id: string;
  name: string;
  group: string;
  width: number | null; // null = the frames' own size
  height: number | null;
  suffix: string; // added to the file name
  note: string;
}

export interface OutputSettings {
  folder: string;
  filename: string;
  quality: Quality;
  keep_frames: boolean;
  exports: ExportSettings[];
}

export interface JobSpec {
  blend_file: string;
  template_id: string | null;
  template_name: string | null;
  render: RenderSettings;
  enhance: EnhanceSettings;
  output: OutputSettings;
  ignore_check_errors: boolean; // "Render anyway" despite red file-check problems
}

export interface Template {
  id: string;
  name: string;
  description: string;
  builtin: boolean;
  render: RenderSettings;
  enhance: EnhanceSettings;
}

export interface BlendInfo {
  blender_version: string;
  scene: string;
  frame_start: number;
  frame_end: number;
  frame_step: number;
  fps: number;
  fps_base: number;
  resolution_x: number;
  resolution_y: number;
  resolution_percent: number;
  engine: string;
  eevee_samples: number | null;
  cycles_samples: number | null;
  camera: string | null;
  cameras: string[];
  camera_cuts: number[];
  objects: number;
  output_path: string;
  file_version?: string;
  checks?: FileCheck[];
  path: string;
}

/** One problem found by the file check (backend/blender_scripts/checks.py). */
export interface FileCheck {
  id: string;
  level: "error" | "warning" | "info"; // error = render will crash/fail, warning = renders wrong
  title: string;
  detail: string;
  items: string[];
  how: string | null;
  fix: "repair" | "relink" | null;
}

export interface MissingFile {
  kind: string;
  name: string;
  path: string;
}

export interface RepairResult {
  output: string;
  result: {
    meshes: { mesh: string; objects: string[]; faces_before: number; faces_after: number; fixed: boolean }[];
    relinked: MissingFile[];
    still_missing: MissingFile[];
  };
  info: BlendInfo;
}

export interface Plan {
  frame_start: number;
  frame_end: number;
  frame_step: number;
  frames: number;
  width: number;
  height: number;
  out_width: number;
  out_height: number;
  src_fps: number;
  out_fps: number;
  out_fps_base: number;
  out_frames: number;
  samples: number | null;
  engine: string;
  upscale: boolean;
  interpolate: boolean;
  render_fps: number;
  fps_map_old: number;
  fps_map_new: number;
  exports?: { preset: string; name: string; suffix: string; width: number; height: number; fit: FitMode | "none" }[];
  duration: number;
}

export interface Estimate {
  plan: Plan;
  steps: Record<string, number>;
  total: number;
  disk_needed_gb: number;
  disk_free_gb: number | null;
}

export type StepStatus = "pending" | "running" | "done" | "failed" | "cancelled";
export type JobStatus = "queued" | "running" | "done" | "failed" | "cancelled" | "interrupted";

export interface Step {
  key: string;
  label: string;
  status: StepStatus;
  done: number;
  total: number;
  detail: string;
  started_at: number | null;
  finished_at: number | null;
  eta: number | null;
  estimate: number | null;
}

export interface JobStats {
  active_seconds?: number;
  run_started_at?: number;
  durations?: Record<string, number>;
  peak_vram_mb?: number;
  min_free_ram_gb?: number;
  camera_cuts?: number[];
  frames_dir?: string;
  preview?: { path: string; label: string; key: string }; // newest finished frame (live preview)
}

export interface JobOutput {
  preset: string;
  name: string;
  path: string;
}

export interface Job {
  id: string;
  name: string;
  spec: JobSpec;
  blend: BlendInfo;
  plan: Plan;
  status: JobStatus;
  order: number;
  created_at: number;
  started_at: number | null;
  finished_at: number | null;
  steps: Step[];
  error: string | null;
  warnings: string[];
  output_file: string | null;
  outputs?: JobOutput[]; // every video made (jobs before exports only have output_file)
  work_dir: string;
  eta: number | null;
  stats: JobStats;
}

export interface GpuStats {
  name: string;
  util: number | null;
  mem_used_mb: number | null;
  mem_total_mb: number | null;
  power_w: number | null;
  temp_c: number | null;
}

export interface SystemSnapshot {
  time?: number;
  cpu?: number;
  ram_total_gb?: number;
  ram_free_gb?: number;
  gpu?: GpuStats | null;
  disk?: { path: string; free_gb: number; total_gb: number } | null;
  other_blenders?: number;
}

export interface AppSettings {
  blender_exe: string;
  work_dir: string;
  default_output_dir: string;
  detected_blender?: string;
  tools?: { realesrgan: boolean; rife: boolean };
}

export interface LiveState {
  system: SystemSnapshot;
  queue: Job[];
  version: number;
  list_version: number;
}
