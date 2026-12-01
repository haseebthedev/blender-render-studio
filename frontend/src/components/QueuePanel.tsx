import { useState, type ReactNode } from "react";
import { ChevronDown, ChevronUp, Clapperboard, FileText, Square, X } from "lucide-react";
import { api } from "../api";
import { duration, elapsed, jobProgress, planSummary } from "../format";
import type { Job } from "../types";
import { FramePreview } from "./FramePreview";
import { LogViewer } from "./LogViewer";
import { StepList } from "./StepList";
import { Badge, Button, Callout, ProgressBar, useToast } from "./ui";

/** "Now rendering" card, then `children` (the estimate + Start card), then the waiting jobs. */
export function QueuePanel({ queue, children }: { queue: Job[]; children?: ReactNode }) {
  const running = queue.find((j) => j.status === "running");
  const waiting = queue.filter((j) => j.status === "queued");
  const [logJob, setLogJob] = useState<Job | null>(null);

  return (
    <>
      <div className="card">
        <header className="panel-head"><h2>Now rendering</h2></header>
        {running ? (
          <RunningJob job={running} onLogs={() => setLogJob(running)} />
        ) : (
          <div className="empty">
            <Clapperboard size={28} />
            <p>Nothing is running.</p>
            <p className="muted small">Set up a render on the left and press Start. Jobs run one at a time.</p>
          </div>
        )}
      </div>
      {children}
      {waiting.length > 0 && (
        <div className="card">
          <header className="panel-head">
            <h2>Up next</h2>
            <Badge>{waiting.length}</Badge>
          </header>
          <ul className="queue-list">
            {waiting.map((j, i) => <QueuedRow key={j.id} job={j} first={i === 0} last={i === waiting.length - 1} />)}
          </ul>
        </div>
      )}
      {logJob && <LogViewer job={logJob} live onClose={() => setLogJob(null)} />}
    </>
  );
}

function RunningJob({ job, onLogs }: { job: Job; onLogs: () => void }) {
  const toast = useToast();
  const progress = jobProgress(job);
  const cancel = async () => {
    if (!window.confirm(`Cancel "${job.name}"?\n\nFinished frames are kept, so you can resume it later from History.`)) return;
    try {
      await api.cancel(job.id);
      toast("Cancelling…");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="running">
      <div>
        <strong className="job-name">{job.name}</strong>
        <div className="muted small">{job.spec.template_name ?? "Custom"} &middot; {planSummary(job.plan)}</div>
      </div>
      <FramePreview job={job} />
      <div className="overall">
        <div className="overall-top">
          <span className="overall-pct">{Math.round(progress * 100)}%</span>
          <span className="muted">{job.eta != null ? `about ${duration(job.eta)} left` : "estimating…"}</span>
        </div>
        <ProgressBar value={progress} />
        <div className="muted small">Working for {duration(elapsed(job))}</div>
      </div>
      <StepList steps={job.steps} />
      {job.warnings.map((w) => <Callout key={w} tone="warning">{w}</Callout>)}
      <div className="row gap">
        <Button variant="danger" size="sm" icon={<Square size={14} />} onClick={cancel}>Cancel</Button>
        <Button variant="ghost" size="sm" icon={<FileText size={14} />} onClick={onLogs}>Logs</Button>
      </div>
    </div>
  );
}

function QueuedRow({ job, first, last }: { job: Job; first: boolean; last: boolean }) {
  const toast = useToast();
  const act = (fn: () => Promise<unknown>) => fn().catch((e: Error) => toast(e.message, "error"));
  const total = job.steps.reduce((sum, s) => sum + (s.estimate ?? 0), 0);
  return (
    <li className="queue-row">
      <div className="queue-row-main">
        <strong>{job.name}</strong>
        <span className="muted small">{job.spec.template_name ?? "Custom"} &middot; {planSummary(job.plan)} &middot; ~{duration(total)}</span>
      </div>
      <div className="queue-row-actions">
        <Button variant="ghost" size="sm" icon={<ChevronUp size={16} />} disabled={first} title="Move up" aria-label="Move up"
                onClick={() => act(() => api.move(job.id, -1))} />
        <Button variant="ghost" size="sm" icon={<ChevronDown size={16} />} disabled={last} title="Move down" aria-label="Move down"
                onClick={() => act(() => api.move(job.id, 1))} />
        <Button variant="ghost" size="sm" icon={<X size={16} />} title="Remove from queue" aria-label="Remove from queue"
                onClick={() => window.confirm(`Remove "${job.name}" from the queue?`) && act(() => api.deleteJob(job.id))} />
      </div>
    </li>
  );
}
