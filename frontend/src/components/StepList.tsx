import { Ban, Circle, CircleCheck, CircleX } from "lucide-react";
import { duration } from "../format";
import type { Step } from "../types";
import { ProgressBar, Spinner } from "./ui";

function stepRight(s: Step): string {
  switch (s.status) {
    case "running":
      return `${s.total > 1 ? `${s.done}/${s.total}` : ""}${s.eta != null ? ` · ${duration(s.eta)} left` : ""}`;
    case "done":
      return s.started_at && s.finished_at ? duration(s.finished_at - s.started_at) : "Done";
    case "failed":
      return "Failed";
    case "cancelled":
      return "Cancelled";
    default:
      return s.estimate != null ? `~${duration(s.estimate)}` : "";
  }
}

const ICONS = {
  pending: <Circle size={16} />,
  running: <Spinner size={16} />,
  done: <CircleCheck size={16} />,
  failed: <CircleX size={16} />,
  cancelled: <Ban size={16} />,
};

export function StepList({ steps }: { steps: Step[] }) {
  return (
    <ol className="steps">
      {steps.map((s) => (
        <li key={s.key} className={`step step-${s.status}`}>
          <span className="step-icon">{ICONS[s.status]}</span>
          <div className="step-body">
            <div className="step-top">
              <span>{s.label}</span>
              <span className="muted small nowrap">{stepRight(s)}</span>
            </div>
            {s.status === "running" && (
              <ProgressBar value={s.total ? s.done / s.total : 0} indeterminate={s.done === 0} />
            )}
            {s.detail && (s.status === "running" || s.status === "done") && <div className="muted small">{s.detail}</div>}
          </div>
        </li>
      ))}
    </ol>
  );
}
