import { useEffect, useState } from "react";
import { Link, Unlink } from "lucide-react";
import { size } from "../format";
import type { BlendInfo, RenderSettings } from "../types";
import { Button, Field, NumberInput, Segmented } from "./ui";

type Patch = (patch: Partial<RenderSettings>) => void;

const QUICK_WIDTHS = [1280, 1920, 2560, 3840];

function gcd(a: number, b: number): number {
  return b ? gcd(b, a % b) : a;
}

/** "5:3", "16:9", or "1.78:1" when the numbers don't reduce nicely. */
export function ratioText(w: number, h: number): string {
  const g = gcd(w, h);
  return w / g <= 50 && h / g <= 50 ? `${w / g}:${h / g}` : `${(w / h).toFixed(2)}:1`;
}

const even = (n: number) => Math.max(16, Math.round(n / 2) * 2);

export function fileFpsOf(blend: BlendInfo | null): number {
  return blend ? blend.fps / (blend.fps_base || 1) : 24;
}

/** Render size: the file's own, a percentage of it, or a custom width x height that keeps the shape by default. */
export function SizeField({ render, blend, onChange }: { render: RenderSettings; blend: BlendInfo | null; onChange: Patch }) {
  const [lock, setLock] = useState(true);
  const fileW = blend?.resolution_x ?? 1920;
  const fileH = blend?.resolution_y ?? 1080;
  const filePct = blend?.resolution_percent ?? 100;
  const aspect = fileW / fileH;
  const mode = render.resolution_x != null ? "custom" : render.resolution_percent != null ? "scale" : "file";
  const pct = render.resolution_percent ?? filePct;
  const current: [number, number] = mode === "custom"
    ? [render.resolution_x!, render.resolution_y!]
    : [Math.floor(fileW * pct / 100), Math.floor(fileH * pct / 100)];

  const setMode = (m: string) => {
    if (m === "file") onChange({ resolution_percent: null, resolution_x: null, resolution_y: null });
    if (m === "scale") onChange({ resolution_percent: render.resolution_percent ?? 100, resolution_x: null, resolution_y: null });
    if (m === "custom") onChange({ resolution_x: even(current[0]), resolution_y: even(current[1]), resolution_percent: null });
  };
  const setWidth = (w: number) => onChange(lock ? { resolution_x: w, resolution_y: even(w / aspect) } : { resolution_x: w });
  const setHeight = (h: number) => onChange(lock ? { resolution_y: h, resolution_x: even(h * aspect) } : { resolution_y: h });
  const toggleLock = () => {
    if (!lock && mode === "custom") onChange({ resolution_y: even(render.resolution_x! / aspect) }); // snap back to the file's shape
    setLock(!lock);
  };
  const reshaped = mode === "custom" && Math.abs(current[0] / current[1] - aspect) > 0.01;

  return (
    <Field wide label="Render size" hint={
      reshaped
        ? <span className="text-warning">Different shape than the file ({ratioText(fileW, fileH)}): the camera shows more or less at the edges. Nothing is stretched.</span>
        : `Renders ${size(current[0], current[1])} (shape ${ratioText(fileW, fileH)}, same as the file).`
    }>
      <Segmented
        label="Render size"
        value={mode}
        options={[
          { value: "file", label: `File (${size(Math.floor(fileW * filePct / 100), Math.floor(fileH * filePct / 100))})` },
          { value: "scale", label: "Scale %" },
          { value: "custom", label: "Custom" },
        ]}
        onChange={setMode}
      />
      {mode === "scale" && (
        <div className="size-row">
          <NumberInput value={render.resolution_percent} min={1} max={400} suffix="%" onChange={(resolution_percent) => onChange({ resolution_percent })} />
          <span className="muted small">of {size(fileW, fileH)}</span>
        </div>
      )}
      {mode === "custom" && (
        <>
          <div className="size-row">
            <DimInput value={render.resolution_x!} onCommit={setWidth} label="Width" />
            <span className="muted">&times;</span>
            <DimInput value={render.resolution_y!} onCommit={setHeight} label="Height" />
            <Button size="sm" variant={lock ? "secondary" : "ghost"} icon={lock ? <Link size={14} /> : <Unlink size={14} />}
                    aria-pressed={lock} onClick={toggleLock}
                    title={lock ? "Keeping the file's shape: width and height change together" : "Width and height are independent"}>
              {lock ? "Keep shape" : "Free"}
            </Button>
            <span className="muted small">{ratioText(current[0], current[1])}</span>
          </div>
          <div className="chips">
            {QUICK_WIDTHS.map((w) => (
              <button type="button" key={w} className="chip chip-button" onClick={() => onChange({ resolution_x: w, resolution_y: even(w / aspect) })}>
                {size(w, even(w / aspect))}
              </button>
            ))}
          </div>
        </>
      )}
    </Field>
  );
}

/** A width/height box that only applies whole numbers of 16 or more, so typing doesn't jump around. */
function DimInput({ value, onCommit, label }: { value: number; onCommit: (v: number) => void; label: string }) {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  return (
    <input
      className="input dim-input"
      inputMode="numeric"
      aria-label={label}
      value={text}
      onChange={(e) => {
        setText(e.target.value);
        const n = Number(e.target.value);
        if (Number.isInteger(n) && n >= 16 && n <= 16384) onCommit(n);
      }}
      onBlur={() => setText(String(value))}
    />
  );
}

/** Frame rate Blender renders at. Uses time remapping, so the video keeps its length and speed. */
export function FpsField({ render, blend, onChange }: { render: RenderSettings; blend: BlendInfo | null; onChange: Patch }) {
  const fileFps = fileFpsOf(blend);
  const choices = [12, 25, 30, 48, 60].filter((f) => Math.abs(f - fileFps) > 0.01);
  const mode = render.fps == null || Math.abs(render.fps - fileFps) < 0.01 ? "file" : choices.includes(render.fps) ? String(render.fps) : "custom";
  const frames = blend ? Math.floor((blend.frame_end - blend.frame_start) / (blend.frame_step || 1)) + 1 : null;
  const newFrames = frames && render.fps && mode !== "file" ? Math.round(frames * render.fps / fileFps) : null;
  const fpsLabel = Number.isInteger(fileFps) ? fileFps : fileFps.toFixed(2);

  return (
    <Field wide label="Frame rate (render)" hint={
      newFrames
        ? `Blender renders ${newFrames} real frames instead of ${frames}: same length and speed, ${render.fps! > fileFps ? "smoother but slower to render" : "faster to render but choppier"}. Baked physics or particle caches may not follow the new rate.`
        : "Blender renders real frames at this rate (no AI). The video keeps its length and speed. For AI-made in-between frames, use section 3."
    }>
      <Segmented
        label="Render frame rate"
        value={mode}
        options={[
          { value: "file", label: `File (${fpsLabel})` },
          ...choices.map((f) => ({ value: String(f), label: String(f) })),
          { value: "custom", label: "Other" },
        ]}
        onChange={(m) => onChange({ fps: m === "file" ? null : m === "custom" ? render.fps ?? 50 : Number(m) })}
      />
      {mode === "custom" && (
        <div className="size-row">
          <NumberInput value={render.fps} min={1} max={240} suffix="fps" onChange={(fps) => onChange({ fps })} />
        </div>
      )}
    </Field>
  );
}
