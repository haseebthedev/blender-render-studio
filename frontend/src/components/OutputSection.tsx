import { FolderOpen } from "lucide-react";
import { api } from "../api";
import { gb } from "../format";
import type { Estimate, OutputSettings, Quality } from "../types";
import { Button, Field, Section, Select, Toggle, useToast } from "./ui";

export function OutputSection({ output, estimate, onChange, onFilenameEdited }: {
  output: OutputSettings;
  estimate: Estimate | null;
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
    <Section index={4} title="Output" hint="Where the finished MP4 is saved.">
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
      <Toggle
        checked={output.keep_frames}
        onChange={(keep_frames) => onChange({ keep_frames })}
        label="Keep the frames"
        description={`Also keep every frame as a PNG in a folder next to the video${estimate ? ` (about ${gb(estimate.disk_needed_gb)})` : ""}. Normally they're deleted when the video is done.`}
      />
    </Section>
  );
}
