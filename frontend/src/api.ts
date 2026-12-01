import type {
  AppSettings, BlendInfo, EnhanceSettings, Estimate, ExportPreset, Job, JobSpec, RenderSettings, RepairResult, Template,
} from "./types";

// Every change request carries this header; the server refuses changes without it,
// so other websites open in the browser can't start jobs on this PC.
const HEADERS = { "Content-Type": "application/json", "X-Render-Studio": "1" };

function errorMessage(text: string, status: number): string {
  try {
    const { detail } = JSON.parse(text);
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail.map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc ?? []).slice(1).join(".")}: ${d.msg}`).join("\n");
    }
  } catch {
    /* not JSON */
  }
  return text || `Request failed (${status})`;
}

async function send(path: string, method = "GET", body?: unknown): Promise<Response> {
  const res = await fetch(path, { method, headers: HEADERS, body: body === undefined ? undefined : JSON.stringify(body) });
  if (!res.ok) throw new Error(errorMessage(await res.text(), res.status));
  return res;
}

async function json<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  return (await send(path, method, body)).json() as Promise<T>;
}

export const api = {
  settings: () => json<AppSettings>("/api/settings"),
  saveSettings: (s: AppSettings) => json<AppSettings>("/api/settings", "PUT", s),
  pick: (kind: "blend" | "folder" | "exe", initial?: string) =>
    json<{ path: string | null }>("/api/dialog", "POST", { kind, initial: initial || null }),
  open: (path: string, reveal = false) => json("/api/open", "POST", { path, reveal }),

  blend: (path: string) => json<BlendInfo>(`/api/blend?path=${encodeURIComponent(path)}`),
  repair: (path: string, searchDir?: string) =>
    json<RepairResult>("/api/blend/repair", "POST", { path, search_dir: searchDir || null }),
  templates: () => json<Template[]>("/api/templates"),
  saveTemplate: (t: { name: string; description: string; render: RenderSettings; enhance: EnhanceSettings }) =>
    json<Template>("/api/templates", "POST", t),
  deleteTemplate: (id: string) => json(`/api/templates/${id}`, "DELETE"),
  estimate: (spec: JobSpec) => json<Estimate>("/api/estimate", "POST", spec),
  exports: () => json<{ presets: ExportPreset[]; platform_max_fps: number }>("/api/exports"),
  /** URL of a job's newest frame (or its thumbnail when done); `key` changes whenever there's a new frame. */
  previewUrl: (id: string, key = "") => `/api/jobs/${id}/preview?k=${encodeURIComponent(key)}`,

  jobs: (scope: "queue" | "history") => json<Job[]>(`/api/jobs?scope=${scope}`),
  createJob: (spec: JobSpec) => json<Job>("/api/jobs", "POST", spec),
  cancel: (id: string) => json(`/api/jobs/${id}/cancel`, "POST"),
  resume: (id: string) => json(`/api/jobs/${id}/resume`, "POST"),
  rerun: (id: string) => json<Job>(`/api/jobs/${id}/rerun`, "POST"),
  move: (id: string, direction: -1 | 1) => json(`/api/jobs/${id}/move`, "POST", { direction }),
  deleteJob: (id: string) => json(`/api/jobs/${id}`, "DELETE"),
  logs: (id: string) => json<string[]>(`/api/jobs/${id}/logs`),
  log: async (id: string, name: string) => (await send(`/api/jobs/${id}/logs/${name}`)).text(),
};
