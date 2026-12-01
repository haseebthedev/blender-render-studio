import { useEffect, useRef, useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { api } from "../api";
import type { Job } from "../types";

const STORAGE_KEY = "render-studio.preview";
const MIN_INTERVAL_MS = 1500; // at most one new picture every 1.5 s

function loadHidden(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === "hidden";
  } catch {
    return false;
  }
}

/** The newest finished frame of a running job. Each new picture is loaded in the
 *  background and swapped in once ready, so the preview never flickers to blank. */
export function FramePreview({ job }: { job: Job }) {
  const [hidden, setHidden] = useState(loadHidden);
  const [shown, setShown] = useState<{ url: string; label: string } | null>(null);
  const lastSwap = useRef(0);
  const preview = job.stats.preview;
  const target = preview ? api.previewUrl(job.id, preview.key) : null;

  useEffect(() => {
    if (!target || hidden || target === shown?.url) return;
    const label = preview?.label ?? "";
    const timer = window.setTimeout(() => {
      const img = new Image();
      img.onload = () => {
        lastSwap.current = Date.now();
        setShown({ url: target, label });
      };
      img.src = target;
    }, Math.max(0, MIN_INTERVAL_MS - (Date.now() - lastSwap.current)));
    return () => window.clearTimeout(timer);
  }, [target, hidden, shown?.url, preview?.label]);

  const toggle = () => {
    const next = !hidden;
    setHidden(next);
    try {
      localStorage.setItem(STORAGE_KEY, next ? "hidden" : "shown");
    } catch {
      /* storage unavailable: the choice just isn't remembered */
    }
  };

  return (
    <div className="preview">
      <div className="preview-head">
        <span className="muted small ellipsis">{hidden ? "Live preview" : shown?.label || "Live preview"}</span>
        <button type="button" className="link-button muted small preview-toggle" onClick={toggle}>
          {hidden ? <><Eye size={14} /> Show</> : <><EyeOff size={14} /> Hide</>}
        </button>
      </div>
      {!hidden && (
        <div className="preview-frame" style={{ aspectRatio: `${job.plan.width} / ${job.plan.height}` }}>
          {shown ? (
            <a href={shown.url} target="_blank" rel="noreferrer" title="Open full size">
              <img src={shown.url} alt={shown.label} />
            </a>
          ) : (
            <span className="muted small">The first frame shows up here once Blender has prepared the shaders.</span>
          )}
        </div>
      )}
    </div>
  );
}
