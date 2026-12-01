import { Check } from "lucide-react";
import { size } from "../format";
import type { ExportPreset, ExportSettings, FitMode } from "../types";
import { ratioText } from "./RenderOutputFields";
import { Field, Segmented } from "./ui";

const FIT_LABELS: Record<FitMode, string> = { crop: "Crop to fill", blur: "Blurred background", bars: "Black bars" };

function presetSize(p: ExportPreset, frame: [number, number] | null): [number, number] | null {
  return p.width && p.height ? [p.width, p.height] : frame;
}

/** Pick which videos to make from the frames, and how frames of another shape should fill them. */
export function ExportsField({ exports, presets, frame, fps, maxFps, filename, onChange }: {
  exports: ExportSettings[];
  presets: ExportPreset[];
  frame: [number, number] | null; // size of the final frames (after AI upscaling)
  fps: number | null; // final video FPS
  maxFps: number;
  filename: string;
  onChange: (exports: ExportSettings[]) => void;
}) {
  const chosen = new Map(exports.map((e) => [e.preset, e]));
  const frameRatio = frame ? frame[0] / frame[1] : null;

  const toggle = (p: ExportPreset) => {
    if (chosen.has(p.id) && exports.length === 1) return; // always keep at least one
    const next = new Map(chosen);
    if (next.has(p.id)) {
      next.delete(p.id);
    } else {
      // very different shapes (like vertical from landscape) default to the blurred-background look
      const target = presetSize(p, frame);
      const far = target && frameRatio && Math.abs(target[0] / target[1] / frameRatio - 1) > 0.15;
      next.set(p.id, { preset: p.id, fit: far ? "blur" : "crop" });
    }
    onChange(presets.filter((x) => next.has(x.id)).map((x) => next.get(x.id)!));
  };
  const setFit = (id: string, fit: FitMode) => onChange(exports.map((e) => (e.preset === id ? { ...e, fit } : e)));

  const selected = presets.filter((p) => chosen.has(p.id));
  const reshaped = selected.filter((p) => {
    const target = presetSize(p, frame);
    return target && frameRatio && Math.abs(target[0] / target[1] - frameRatio) > 0.01;
  });

  return (
    <Field wide label="Export as" hint="One render, several videos: each extra export takes about a minute.">
      <div className="export-grid" role="group" aria-label="Export as">
        {presets.map((p) => {
          const on = chosen.has(p.id);
          const target = presetSize(p, frame);
          return (
            <button key={p.id} type="button" className={`export ${on ? "active" : ""}`} aria-pressed={on} onClick={() => toggle(p)}
                    title={on && exports.length === 1 ? "At least one export is needed" : p.note || undefined}>
              <span className="export-head">
                <strong>{p.name}</strong>
                {on && <Check size={14} />}
              </span>
              <span className="muted small">
                {target ? `${size(target[0], target[1])} · ${ratioText(target[0], target[1])}` : "as rendered"}
              </span>
            </button>
          );
        })}
      </div>

      {reshaped.map((p) => {
        const [w, h] = presetSize(p, frame)!;
        const fit = chosen.get(p.id)!.fit;
        const targetRatio = w / h;
        const kept = targetRatio < frameRatio!
          ? `keeps the middle ${Math.round((targetRatio / frameRatio!) * 100)}% of the width`
          : `keeps the middle ${Math.round((frameRatio! / targetRatio) * 100)}% of the height`;
        const explain = fit === "crop" ? `Fills the screen and ${kept}. Action near the edges is cut off.`
          : fit === "blur" ? "Whole picture, with a blurred copy of it filling the empty space."
          : "Whole picture, with black bars filling the empty space.";
        return (
          <div className="fit-row" key={p.id}>
            <div className="fit-row-head">
              <strong className="small">{p.name}</strong>
              <span className="muted small">{ratioText(w, h)} from a {ratioText(frame![0], frame![1])} video</span>
            </div>
            <Segmented label={`${p.name} fit`} value={fit}
                       options={(Object.keys(FIT_LABELS) as FitMode[]).map((f) => ({ value: f, label: FIT_LABELS[f] }))}
                       onChange={(f) => setFit(p.id, f)} />
            <span className="field-hint">{explain}</span>
          </div>
        );
      })}

      <ExportWarnings selected={selected} exports={exports} frame={frame} fps={fps} maxFps={maxFps} />

      {filename && (
        <div className="export-files muted small">
          Creates: {selected.map((p) => <code key={p.id}>{filename}{p.suffix ? `_${p.suffix}` : ""}.mp4</code>)}
        </div>
      )}
    </Field>
  );
}

function ExportWarnings({ selected, exports, frame, fps, maxFps }: {
  selected: ExportPreset[]; exports: ExportSettings[]; frame: [number, number] | null; fps: number | null; maxFps: number;
}) {
  const warnings: string[] = [];
  if (frame) {
    for (const p of selected) {
      if (!p.width || !p.height) continue;
      const fit = exports.find((e) => e.preset === p.id)?.fit;
      // how much the frames get enlarged to fill (crop) or fit (blur / bars) the export
      const zoom = fit === "crop" ? Math.max(p.width / frame[0], p.height / frame[1]) : Math.min(p.width / frame[0], p.height / frame[1]);
      if (zoom > 1.05) {
        warnings.push(`${p.name}: the frames get enlarged ${zoom.toFixed(1)}x, so it will look a little soft. AI upscale (section 3) makes it sharper.`);
      }
    }
  }
  if (fps && fps > maxFps + 0.01 && selected.some((p) => p.width)) {
    warnings.push(`YouTube, Instagram and TikTok play at most ${maxFps} fps; this video is ${Math.round(fps)} fps.`);
  }
  if (!warnings.length) return null;
  return (
    <ul className="export-warnings">
      {warnings.map((w) => <li key={w} className="text-warning small">{w}</li>)}
    </ul>
  );
}
