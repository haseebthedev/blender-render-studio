import type { Job, Plan } from "./types";

/** "45 s", "8 min", "1 h 05 min". */
export function duration(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return "-";
  const s = Math.max(0, Math.round(seconds));
  if (s < 90) return `${s} s`;
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min`;
  return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
}

export function gb(value: number | null | undefined): string {
  if (value == null) return "-";
  return `${value >= 10 ? value.toFixed(0) : value.toFixed(1)} GB`;
}

export function dateTime(ts: number | null | undefined): string {
  if (!ts) return "-";
  return new Date(ts * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function size(w: number, h: number): string {
  return `${w}×${h}`;
}

export function fps(value: number): string {
  return `${Number.isInteger(value) ? value : value.toFixed(2)} fps`;
}

/** "2400×1440 · 60 fps · 2000 frames" */
export function planSummary(p: Plan): string {
  return `${size(p.out_width, p.out_height)} · ${fps(p.out_fps / (p.out_fps_base || 1))} · ${p.out_frames} frames`;
}

export function fileName(path: string): string {
  return path.split(/[\\/]/).pop() ?? path;
}

export function fileStem(path: string): string {
  return fileName(path).replace(/\.[^.]+$/, "");
}

/** Overall progress 0..1, weighting each step by how long it was expected to take. */
export function jobProgress(job: Job): number {
  const weight = (s: Job["steps"][number]) => Math.max(s.estimate ?? 1, 1);
  const total = job.steps.reduce((sum, s) => sum + weight(s), 0);
  const done = job.steps.reduce((sum, s) => {
    if (s.status === "done") return sum + weight(s);
    if (s.status === "running" && s.total > 0) return sum + weight(s) * Math.min(1, s.done / s.total);
    return sum;
  }, 0);
  return total ? done / total : 0;
}

/** Time the job has actually been working (runs before a resume + the current run). */
export function elapsed(job: Job): number | null {
  if (!job.started_at) return null;
  const current = job.status === "running" && job.stats.run_started_at ? Date.now() / 1000 - job.stats.run_started_at : 0;
  return (job.stats.active_seconds ?? 0) + current;
}
