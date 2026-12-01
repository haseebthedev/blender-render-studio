import { useEffect, useState } from "react";
import { FileText, FolderOpen, Play, RotateCcw, RefreshCw, Trash } from "lucide-react";
import { api } from "../api";
import { dateTime, duration, planSummary } from "../format";
import type { Job, JobStatus } from "../types";
import { LogViewer } from "./LogViewer";
import { StepList } from "./StepList";
import { Badge, Button, Callout, Spinner, useToast } from "./ui";

const STATUS: Record<JobStatus, { label: string; tone: "success" | "danger" | "warning" | "neutral" | "accent" }> = {
  done: { label: "Done", tone: "success" },
  failed: { label: "Failed", tone: "danger" },
  cancelled: { label: "Cancelled", tone: "neutral" },
  interrupted: { label: "Interrupted", tone: "warning" },
  queued: { label: "Queued", tone: "accent" },
  running: { label: "Running", tone: "accent" },
};
const RESUMABLE: JobStatus[] = ["failed", "cancelled", "interrupted"];

export function HistoryView({ listVersion }: { listVersion: number | undefined }) {
  const toast = useToast();
  const [jobs, setJobs] = useState<Job[] | null>(null);

  useEffect(() => {
    api.jobs("history").then(setJobs).catch((e: Error) => toast(e.message, "error"));
  }, [listVersion, toast]);

  if (jobs === null) return <p className="muted loading-line"><Spinner /> Loading history…</p>;
  return (
    <div className="history">
      <header className="page-head">
        <h1>History</h1>
        <p className="muted">Every finished, failed or cancelled job. Stopped jobs can be resumed: finished frames are kept.</p>
      </header>
      {jobs.length === 0 ? (
        <div className="card empty">
          <p>No jobs yet.</p>
          <p className="muted small">Finished renders show up here with their settings, timings and video.</p>
        </div>
      ) : (
        jobs.map((job) => <HistoryRow key={job.id} job={job} />)
      )}
    </div>
  );
}

function HistoryRow({ job }: { job: Job }) {
  const toast = useToast();
  const [open, setOpen] = useState(job.status === "failed");
  const [logs, setLogs] = useState(false);
  const status = STATUS[job.status];
  const [thumb, setThumb] = useState(true);
  // jobs made before exports only have output_file
  const outputs = job.outputs?.length ? job.outputs
    : job.output_file ? [{ preset: "original", name: "Video", path: job.output_file }] : [];
  const playable = job.status === "done" && outputs.length > 0;
  const act = async (fn: () => Promise<unknown>, done?: string) => {
    try {
      await fn();
      if (done) toast(done, "success");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <article className="card history-row">
      {thumb && (
        <button type="button" className="history-thumb" title={playable ? `Play ${outputs[0].name}` : job.name}
                onClick={() => playable && act(() => api.open(outputs[0].path))} disabled={!playable}>
          <img src={api.previewUrl(job.id)} alt="" loading="lazy" onError={() => setThumb(false)} />
        </button>
      )}
      <div className="history-main">
        <div className="history-title">
          <Badge tone={status.tone}>{status.label}</Badge>
          <button className="link-button" onClick={() => setOpen(!open)} aria-expanded={open}>
            <strong>{job.name}</strong>
          </button>
        </div>
        <div className="muted small">
          {dateTime(job.finished_at ?? job.created_at)} &middot; {job.spec.template_name ?? "Custom"} &middot; {planSummary(job.plan)}
          {job.stats.active_seconds ? <> &middot; took {duration(job.stats.active_seconds)}</> : null}
        </div>
        <div className="muted small ellipsis" title={job.spec.blend_file}>{job.spec.blend_file}</div>
      </div>
      <div className="history-actions">
        {playable && (
          <Button size="sm" icon={<FolderOpen size={14} />} title="Show the videos in Explorer"
                  onClick={() => act(() => api.open(outputs[0].path, true))}>Show</Button>
        )}
        {RESUMABLE.includes(job.status) && (
          <Button size="sm" variant="primary" icon={<RotateCcw size={14} />} onClick={() => act(() => api.resume(job.id), `"${job.name}" is back in the queue.`)}>
            Resume
          </Button>
        )}
        <Button size="sm" variant="ghost" icon={<RefreshCw size={14} />} title="Start a new job with the same settings"
                onClick={() => act(() => api.rerun(job.id), `"${job.name}" added to the queue again.`)}>
          Run again
        </Button>
        <Button size="sm" variant="ghost" icon={<FileText size={14} />} onClick={() => setLogs(true)}>Logs</Button>
        <Button size="sm" variant="ghost" icon={<Trash size={14} />} title="Delete from history" aria-label="Delete from history"
                onClick={() => window.confirm(`Delete "${job.name}" from history? The video file itself is kept.`) && act(() => api.deleteJob(job.id))} />
      </div>
      {playable && (
        <div className="history-outputs">
          {outputs.map((o) => (
            <Button key={o.path} size="sm" variant="primary" icon={<Play size={14} />} title={o.path}
                    onClick={() => act(() => api.open(o.path))}>
              {outputs.length > 1 ? o.name : "Play"}
            </Button>
          ))}
        </div>
      )}
      {job.error && <Callout tone="error" title="What went wrong"><pre className="pre-wrap">{job.error}</pre></Callout>}
      {open && (
        <div className="history-details">
          <StepList steps={job.steps} />
          {job.warnings.map((w) => <Callout key={w} tone="warning">{w}</Callout>)}
          <dl className="facts">
            {outputs.map((o) => (
              <div key={o.path}><dt>{outputs.length > 1 ? o.name : "Video"}</dt><dd className="ellipsis" title={o.path}>{o.path}</dd></div>
            ))}
            {job.stats.frames_dir && <div><dt>Frames kept in</dt><dd className="ellipsis">{job.stats.frames_dir}</dd></div>}
            {job.stats.peak_vram_mb != null && <div><dt>Peak graphics memory</dt><dd>{(job.stats.peak_vram_mb / 1024).toFixed(1)} GB</dd></div>}
            {job.stats.min_free_ram_gb != null && <div><dt>Lowest free RAM</dt><dd>{job.stats.min_free_ram_gb.toFixed(1)} GB</dd></div>}
            {job.stats.camera_cuts && <div><dt>Camera cuts at frames</dt><dd>{job.stats.camera_cuts.join(", ") || "none"}</dd></div>}
          </dl>
        </div>
      )}
      {logs && <LogViewer job={job} onClose={() => setLogs(false)} />}
    </article>
  );
}
