import { Clock, HardDrive, ListPlus, Play } from "lucide-react";
import { duration, gb, planSummary } from "../format";
import type { Estimate, FileCheck, Job } from "../types";
import { Button, Callout, Spinner } from "./ui";

export const STEP_NAMES: Record<string, string> = {
  render: "Render", upscale: "Upscale", interpolate: "Smooth motion", encode: "MP4", finish: "Save",
};

export function SummaryBar({ blendReady, estimate, error, running, blockers, exportNames, onRenderAnyway, canSubmit, submitting, onSubmit }: {
  blendReady: boolean;
  estimate: Estimate | null;
  error: string | null;
  running: Job | null;
  blockers: FileCheck[]; // red file-check problems that block Start
  exportNames: Record<string, string>; // export preset id -> name
  onRenderAnyway: () => void;
  canSubmit: boolean;
  submitting: boolean;
  onSubmit: () => void;
}) {
  const diskLow = estimate?.disk_free_gb != null && estimate.disk_needed_gb > estimate.disk_free_gb * 0.9;
  const stepName = (key: string) => key === "export_original" ? "MP4"
    : key.startsWith("export_") ? exportNames[key.slice("export_".length)] ?? "Export"
    : STEP_NAMES[key] ?? key;
  const extraExports = (estimate?.plan.exports ?? []).filter((e) => e.preset !== "original").length;
  return (
    <div className="card summary">
      <div className="summary-main">
        {blockers.length > 0 && (
          <Callout tone="error" title="The file check found problems that will make the render fail">
            {blockers.map((b) => b.title).join("; ")}. Use <strong>Repair a copy</strong> in step 1, or{" "}
            <button type="button" className="text-link" onClick={onRenderAnyway}>render anyway</button>.
          </Callout>
        )}
        {!blendReady ? (
          <p className="muted">Choose a .blend file to see how long it will take.</p>
        ) : error ? (
          <Callout tone="error" title="These settings won't work">{error}</Callout>
        ) : !estimate ? (
          <p className="muted loading-line"><Spinner /> Estimating…</p>
        ) : (
          <>
            <div className="summary-big"><Clock size={20} /> About {duration(estimate.total)}</div>
            <div className="summary-line">
              {planSummary(estimate.plan)} &middot; {duration(estimate.plan.duration)} of video
              {extraExports > 0 && <> &middot; {extraExports} export{extraExports > 1 ? "s" : ""}</>}
            </div>
            <div className="chips">
              {Object.entries(estimate.steps).filter(([k]) => k !== "finish").map(([k, v]) => (
                <span className="chip" key={k}>{stepName(k)} {duration(v)}</span>
              ))}
            </div>
            <div className={`summary-line small ${diskLow ? "text-danger" : "muted"}`}>
              <HardDrive size={14} /> Needs about {gb(estimate.disk_needed_gb)} of temporary space
              {estimate.disk_free_gb != null && <> &middot; {gb(estimate.disk_free_gb)} free</>}
              {diskLow && <> &middot; not enough room! Free some space or change the work folder in Settings.</>}
            </div>
          </>
        )}
      </div>
      <div className="summary-action">
        <Button variant="primary" size="lg" icon={running ? <ListPlus size={18} /> : <Play size={18} />}
                disabled={!canSubmit} loading={submitting} onClick={onSubmit}>
          {running ? "Add to queue" : "Start render"}
        </Button>
        {running && <span className="muted small">Starts after "{running.name}"</span>}
      </div>
    </div>
  );
}
