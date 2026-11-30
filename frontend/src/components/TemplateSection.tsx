import { useState } from "react";
import { Check, RotateCcw, Save, SlidersHorizontal, Trash } from "lucide-react";
import { api } from "../api";
import { size } from "../format";
import type { BlendInfo, EnhanceSettings, RenderSettings, Template } from "../types";
import { Badge, Button, Field, Modal, NumberInput, Section, Segmented, Select, useToast } from "./ui";

export function templateSummary(render: RenderSettings, enhance: EnhanceSettings): string {
  const parts: string[] = [];
  if (render.samples != null) parts.push(`${render.samples} samples`);
  if (render.resolution_percent != null) parts.push(`${render.resolution_percent}% size`);
  if (render.simplify_subdivision != null) parts.push(`subdivision max ${render.simplify_subdivision}`);
  if (render.shadow_resolution_scale != null) parts.push(`shadows ${Math.round(render.shadow_resolution_scale * 100)}%`);
  if (render.raytracing != null) parts.push(render.raytracing ? "ray tracing on" : "ray tracing off");
  if (render.backend === "opengl") parts.push("OpenGL");
  if (Object.keys(render.extra).length) parts.push(`+${Object.keys(render.extra).length} extra`);
  if (enhance.scale > 1) parts.push(`${enhance.scale}x upscale`);
  if (enhance.fps) parts.push(`${enhance.fps} fps`);
  return parts.length ? parts.join(" · ") : "file settings, nothing changed";
}

export function TemplateSection(props: {
  templates: Template[];
  selectedId: string;
  customized: boolean;
  render: RenderSettings;
  enhance: EnhanceSettings;
  blend: BlendInfo | null;
  onSelect: (t: Template) => void;
  onRenderChange: (patch: Partial<RenderSettings>, isCustomization?: boolean) => void;
  onSaved: (t: Template) => void;
  onDeleted: (id: string) => void;
}) {
  const { templates, selectedId, customized, render, enhance, blend } = props;
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const selected = templates.find((t) => t.id === selectedId);

  const remove = async (t: Template) => {
    if (!window.confirm(`Delete the template "${t.name}"?`)) return;
    try {
      await api.deleteTemplate(t.id);
      props.onDeleted(t.id);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <Section
      index={2}
      title="Template"
      hint="Ready-made settings from the speed and quality tests. Pick one, then fine-tune if you like."
      aside={customized && <Badge tone="warning">Customized</Badge>}
    >
      <div className="template-grid" role="radiogroup" aria-label="Template">
        {templates.map((t) => {
          const active = t.id === selectedId;
          return (
            <div key={t.id} className={`template ${active ? "active" : ""}`}>
              <button type="button" role="radio" aria-checked={active} className="template-main" onClick={() => props.onSelect(t)}>
                <span className="template-head">
                  <strong>{t.name}</strong>
                  {active && <Check size={16} className="template-check" />}
                </span>
                <span className="template-desc">{t.description}</span>
                <span className="template-sum">{templateSummary(t.render, t.enhance)}</span>
              </button>
              {!t.builtin && (
                <button type="button" className="template-delete" title="Delete template" onClick={() => remove(t)}>
                  <Trash size={14} />
                </button>
              )}
            </div>
          );
        })}
      </div>

      <div className="row gap wrap">
        <Button variant="ghost" icon={<SlidersHorizontal size={16} />} onClick={() => setOpen(!open)} aria-expanded={open}>
          {open ? "Hide render settings" : "Fine-tune render settings"}
        </Button>
        {customized && selected && (
          <Button variant="ghost" icon={<RotateCcw size={16} />} onClick={() => props.onSelect(selected)}>Back to "{selected.name}"</Button>
        )}
        <Button variant="ghost" icon={<Save size={16} />} onClick={() => setSaving(true)}>Save as template</Button>
      </div>
      {open && <RenderOptions render={render} blend={blend} onChange={props.onRenderChange} />}
      {saving && (
        <SaveTemplateModal
          render={render}
          enhance={enhance}
          onClose={() => setSaving(false)}
          onSaved={(t) => {
            setSaving(false);
            toast(`Template "${t.name}" saved.`, "success");
            props.onSaved(t);
          }}
        />
      )}
    </Section>
  );
}

function RenderOptions({ render, blend, onChange }: {
  render: RenderSettings; blend: BlendInfo | null; onChange: (patch: Partial<RenderSettings>, isCustomization?: boolean) => void;
}) {
  const fileSamples = blend ? (blend.engine === "CYCLES" ? blend.cycles_samples : blend.eevee_samples) : null;
  const pct = render.resolution_percent ?? blend?.resolution_percent ?? 100;
  return (
    <div className="options-grid">
      <Field label="Samples" hint="Fewer = faster. In testing, 8 looked the same as 64.">
        <NumberInput value={render.samples} min={1} max={4096} placeholder={fileSamples ? `File: ${fileSamples}` : "File setting"}
                     onChange={(samples) => onChange({ samples })} />
      </Field>
      <Field label="Resolution" hint={blend ? `Renders ${size(Math.floor(blend.resolution_x * pct / 100), Math.floor(blend.resolution_y * pct / 100))}` : "Percent of the file's size"}>
        <NumberInput value={render.resolution_percent} min={1} max={400} suffix="%" placeholder={blend ? `File: ${blend.resolution_percent}` : "File"}
                     onChange={(resolution_percent) => onChange({ resolution_percent })} />
      </Field>
      <Field label="First frame" hint="Render only part of the animation, e.g. for a quick test.">
        <NumberInput value={render.frame_start} placeholder={blend ? `File: ${blend.frame_start}` : "File"}
                     onChange={(frame_start) => onChange({ frame_start }, false)} />
      </Field>
      <Field label="Last frame">
        <NumberInput value={render.frame_end} placeholder={blend ? `File: ${blend.frame_end}` : "File"}
                     onChange={(frame_end) => onChange({ frame_end }, false)} />
      </Field>
      <Field label="Smoothing detail (subdivision)" hint="Caps how smooth round shapes get. Level 1 saved ~15% time.">
        <Select
          value={render.simplify_subdivision == null ? "" : String(render.simplify_subdivision)}
          options={[{ value: "", label: "File setting" }, ...[0, 1, 2, 3, 4, 5, 6].map((n) => ({ value: String(n), label: `Max level ${n}` }))]}
          onChange={(v) => onChange({ simplify_subdivision: v === "" ? null : Number(v) })}
        />
      </Field>
      <Field label="Shadow detail">
        <Select
          value={render.shadow_resolution_scale == null ? "" : String(render.shadow_resolution_scale)}
          options={[{ value: "", label: "File setting" }, { value: "1", label: "Full" }, { value: "0.5", label: "Half" }, { value: "0.25", label: "Quarter" }]}
          onChange={(v) => onChange({ shadow_resolution_scale: v === "" ? null : Number(v) })}
        />
      </Field>
      <Field label="Ray tracing" hint="Turning it off changed reflections noticeably in testing.">
        <Select
          value={render.raytracing == null ? "" : render.raytracing ? "on" : "off"}
          options={[{ value: "", label: "File setting" }, { value: "on", label: "On" }, { value: "off", label: "Off" }]}
          onChange={(v) => onChange({ raytracing: v === "" ? null : v === "on" })}
        />
      </Field>
      <Field label="Graphics system" hint="Vulkan was ~1.7x faster than OpenGL in testing.">
        <Segmented label="Graphics system" value={render.backend}
                   options={[{ value: "vulkan", label: "Vulkan" }, { value: "opengl", label: "OpenGL" }]}
                   onChange={(backend) => onChange({ backend })} />
      </Field>
      <ExtraSettings extra={render.extra} onChange={(extra) => onChange({ extra })} />
    </div>
  );
}

/** Any other Blender scene setting, one per line: path = value (value in JSON, e.g. 4, true or "4"). */
function ExtraSettings({ extra, onChange }: { extra: Record<string, unknown>; onChange: (e: Record<string, unknown>) => void }) {
  const toText = (e: Record<string, unknown>) => Object.entries(e).map(([k, v]) => `${k} = ${JSON.stringify(v)}`).join("\n");
  const [text, setText] = useState(toText(extra));
  const [error, setError] = useState<string | null>(null);

  const apply = () => {
    const result: Record<string, unknown> = {};
    for (const [i, line] of text.split("\n").entries()) {
      if (!line.trim()) continue;
      const m = line.match(/^\s*([A-Za-z_][\w.]*)\s*=\s*(.+?)\s*$/);
      if (!m) return setError(`Line ${i + 1}: write it as  path = value`);
      try {
        result[m[1]] = JSON.parse(m[2]);
      } catch {
        result[m[1]] = m[2];
      }
    }
    setError(null);
    onChange(result);
  };

  return (
    <Field
      wide
      label="Extra Blender settings (advanced)"
      hint={error ?? <>One per line, relative to the scene. Example: <code>eevee.fast_gi_resolution = "4"</code></>}
    >
      <textarea className="input mono" rows={3} value={text} spellCheck={false}
                placeholder='render.film_transparent = true' onChange={(e) => setText(e.target.value)} onBlur={apply} />
    </Field>
  );
}

function SaveTemplateModal({ render, enhance, onClose, onSaved }: {
  render: RenderSettings; enhance: EnhanceSettings; onClose: () => void; onSaved: (t: Template) => void;
}) {
  const toast = useToast();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  // the frame range belongs to one job, so it isn't saved in templates
  const templateRender = { ...render, frame_start: null, frame_end: null };

  const save = async () => {
    setBusy(true);
    try {
      onSaved(await api.saveTemplate({ name, description, render: templateRender, enhance }));
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title="Save as template"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" icon={<Save size={16} />} disabled={!name.trim()} loading={busy} onClick={save}>Save template</Button>
        </>
      }
    >
      <p className="muted">{templateSummary(templateRender, enhance)}</p>
      <Field label="Name">
        <input className="input" value={name} autoFocus onChange={(e) => setName(e.target.value)}
               onKeyDown={(e) => e.key === "Enter" && name.trim() && save()} placeholder="e.g. YouTube 1440p60" />
      </Field>
      <Field label="Description (optional)">
        <textarea className="input" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
      </Field>
    </Modal>
  );
}
