import { FolderOpen } from "lucide-react";
import { api } from "../api";
import { gb } from "../format";
import type { Estimate, ExportPreset, OutputSettings, Quality } from "../types";
import { ExportsField } from "./ExportsField";
import { Button, Field, Section, Select, Toggle, useToast } from "./ui";

export function OutputSection({ output, estimate, presets, maxFps, frame, onChange, onFilenameEdited }: {
  output: OutputSettings;
  estimate: Estimate | null;
  presets: ExportPreset[];
  maxFps: number;
  frame: [number, number] | null; // size of the final frames, for the export choices
  onChange: (patch: Partial<OutputSettings>) => void;
  onFilenameEdited: () => void;
}) {
  const toast = useToast();
  const browse = async () => {
    try {
      const picked = await api.pick("folder", output.folder);
      if (picked.path) onChange({ folder: picked.path });
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <Section index={4} title="Output" hint="Where the finished videos are saved, and in which sizes.">
      <Field label="Folder" hint="Created if it doesn't exist.">
        <div className="path-row">
          <input className="input" value={output.folder} spellCheck={false} onChange={(e) => onChange({ folder: e.target.value })} />
          <Button icon={<FolderOpen size={16} />} onClick={browse}>Browse…</Button>
        </div>
      </Field>
      <div className="options-grid">
        <Field label="File name" hint="If a file with this name exists, a number is added.">
          <span className="input-wrap">
            <input className="input" value={output.filename} spellCheck={false}
                   onChange={(e) => {
                     onFilenameEdited();
                     onChange({ filename: e.target.value });
                   }} />
            <span className="input-suffix">.mp4</span>
          </span>
        </Field>
        <Field label="Video quality">
          <Select<Quality>
            value={output.quality}
            options={[
              { value: "HIGH", label: "High (recommended)" },
              { value: "PERC_LOSSLESS", label: "Near-lossless (big file)" },
              { value: "LOSSLESS", label: "Lossless (huge file)" },
              { value: "MEDIUM", label: "Medium (smaller file)" },
              { value: "LOW", label: "Low (smallest file)" },
            ]}
            onChange={(quality) => onChange({ quality })}
          />
        </Field>
      </div>
      {presets.length > 0 && (
        <ExportsField
          exports={output.exports}
          presets={presets}
          frame={frame}
          fps={estimate ? estimate.plan.out_fps / (estimate.plan.out_fps_base || 1) : null}
          maxFps={maxFps}
          filename={output.filename}
          onChange={(exports) => onChange({ exports })}
        />
      )}
      <Toggle
        checked={output.keep_frames}
        onChange={(keep_frames) => onChange({ keep_frames })}
        label="Keep the frames"
        description={`Also keep every frame as a PNG in a folder next to the video${estimate ? ` (about ${gb(estimate.disk_needed_gb)})` : ""}. Normally they're deleted when the video is done.`}
      />
    </Section>
  );
}
