import { useEffect, useState } from "react";
import { CircleCheck, CircleX, FolderOpen, Save } from "lucide-react";
import { api } from "../api";
import type { AppSettings } from "../types";
import { Button, Field, Section, Spinner, useToast } from "./ui";

export function SettingsView({ settings, onSaved }: { settings: AppSettings | null; onSaved: (s: AppSettings) => void }) {
  const toast = useToast();
  const [form, setForm] = useState<AppSettings | null>(settings);
  const [saving, setSaving] = useState(false);
  useEffect(() => setForm(settings), [settings]);

  if (!form) return <p className="muted loading-line"><Spinner /> Loading settings…</p>;

  const pick = async (key: "blender_exe" | "work_dir" | "default_output_dir", kind: "exe" | "folder") => {
    try {
      const picked = await api.pick(kind, form[key]);
      if (picked.path) setForm({ ...form, [key]: picked.path });
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const save = async () => {
    setSaving(true);
    try {
      const saved = await api.saveSettings(form);
      onSaved(saved);
      toast("Settings saved.", "success");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };

  const pathField = (key: "blender_exe" | "work_dir" | "default_output_dir", label: string, hint: string, kind: "exe" | "folder") => (
    <Field label={label} hint={hint}>
      <div className="path-row">
        <input className="input" value={form[key]} spellCheck={false} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
        <Button icon={<FolderOpen size={16} />} onClick={() => pick(key, kind)}>Browse…</Button>
      </div>
    </Field>
  );

  return (
    <div className="settings">
      <header className="page-head">
        <h1>Settings</h1>
      </header>
      <Section title="Programs and folders">
        {pathField("blender_exe", "Blender", form.detected_blender ? `Newest Blender found on this PC: ${form.detected_blender}` : "blender.exe of the Blender version to use", "exe")}
        {pathField("work_dir", "Work folder", "Temporary frames go here while a job runs (can be 10+ GB). Pick a drive with plenty of space.", "folder")}
        {pathField("default_output_dir", "Default output folder", "Where new videos go unless you choose another folder.", "folder")}
        <div className="row">
          <Button variant="primary" icon={<Save size={16} />} loading={saving} onClick={save}>Save settings</Button>
        </div>
      </Section>
      <Section title="AI tools" hint="Installed in the tools folder of this app. Both run on the graphics card (Vulkan).">
        <ul className="tool-list">
          <li>{form.tools?.realesrgan ? <CircleCheck size={16} className="text-success" /> : <CircleX size={16} className="text-danger" />} Real-ESRGAN (upscaling)</li>
          <li>{form.tools?.rife ? <CircleCheck size={16} className="text-success" /> : <CircleX size={16} className="text-danger" />} RIFE (smoother motion)</li>
        </ul>
        {!(form.tools?.realesrgan && form.tools?.rife) && (
          <p className="muted small">Missing tools can be downloaded with <code>scripts\fetch_tools.py</code>.</p>
        )}
      </Section>
    </div>
  );
}
