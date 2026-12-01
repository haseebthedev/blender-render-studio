import type { EnhanceSettings, Plan, Scale, UpscaleModel } from "../types";
import { duration, planSummary } from "../format";
import { Field, NumberInput, Section, Segmented, Select, Toggle } from "./ui";

const MODEL_SCALES: Record<UpscaleModel, Scale[]> = { animevideo: [2, 3, 4], x4plus: [4], "x4plus-anime": [4] };
const FPS_CHOICES = [30, 48, 60];
const MODEL_HINTS: Record<UpscaleModel, string> = {
  animevideo: "Best for cartoon and clean 3D, and flickers least. 2×, 3× or 4×.",
  x4plus: "For photo-real scenes. Much slower.",
  "x4plus-anime": "Still-image anime style. Can flicker more in video.",
};

export function EnhanceSection({ enhance, renderFps, plan, onChange }: {
  enhance: EnhanceSettings;
  renderFps: number; // the FPS Blender renders at; the AI frame rate builds on top of it
  plan: Plan | null;
  onChange: (patch: Partial<EnhanceSettings>) => void;
}) {
  const srcFps = renderFps;
  const choices = FPS_CHOICES.filter((f) => f > srcFps + 0.01);
  const fpsMode = enhance.fps == null || enhance.fps <= srcFps + 0.01 ? "same" : choices.includes(enhance.fps) ? String(enhance.fps) : "custom";
  const interpolating = fpsMode !== "same";

  return (
    <Section index={3} title="Enhance with AI" hint="Optional. Runs on your graphics card after Blender has rendered the frames.">
      <div className="options-grid">
        <Field label="Upscale (Real-ESRGAN)" hint="Makes every frame bigger and sharper. Very fine textures get a little smoother.">
          <Segmented
            label="Upscale"
            value={enhance.scale}
            options={([1, 2, 3, 4] as Scale[]).map((s) => ({
              value: s,
              label: s === 1 ? "Off" : `${s}×`,
              disabled: s > 1 && !MODEL_SCALES[enhance.model].includes(s),
              title: s > 1 && !MODEL_SCALES[enhance.model].includes(s) ? "This model only does 4x" : undefined,
            }))}
            onChange={(scale) => onChange({ scale })}
          />
        </Field>
        {enhance.scale > 1 && (
          <Field label="Upscale model" hint={MODEL_HINTS[enhance.model]}>
            <Select<UpscaleModel>
              value={enhance.model}
              options={[
                { value: "animevideo", label: "Anime video (recommended)" },
                { value: "x4plus", label: "General / photo-real (4× only)" },
                { value: "x4plus-anime", label: "Anime art (4× only)" },
              ]}
              onChange={(model) => onChange({ model, scale: MODEL_SCALES[model].includes(enhance.scale) ? enhance.scale : 4 })}
            />
          </Field>
        )}
        <Field wide label="Frame rate (RIFE)" hint="Creates in-between frames for smoother motion. The video's length and speed stay the same.">
          <Segmented
            label="Frame rate"
            value={fpsMode}
            options={[
              { value: "same", label: `Same (${Number.isInteger(srcFps) ? srcFps : srcFps.toFixed(2)})` },
              ...choices.map((f) => ({ value: String(f), label: `${f}` })),
              { value: "custom", label: "Other" },
            ]}
            onChange={(mode) => onChange({ fps: mode === "same" ? null : mode === "custom" ? enhance.fps && enhance.fps > srcFps ? enhance.fps : 120 : Number(mode) })}
          />
          {fpsMode === "custom" && (
            <NumberInput value={enhance.fps} min={Math.ceil(srcFps) + 1} max={240} suffix="fps" onChange={(fps) => onChange({ fps })} />
          )}
        </Field>
        {interpolating && (
          <Toggle
            checked={enhance.fix_cuts}
            onChange={(fix_cuts) => onChange({ fix_cuts })}
            label="Keep camera cuts sharp"
            description="At camera switches, use a real frame instead of a smeared mix of the two shots."
          />
        )}
      </div>
      {plan && (plan.upscale || plan.interpolate) && (
        <p className="result-line">Final video: <strong>{planSummary(plan)}</strong> ({duration(plan.duration)} long)</p>
      )}
    </Section>
  );
}
