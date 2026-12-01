import { useEffect, useState } from "react";
import { FolderOpen, X } from "lucide-react";
import { api } from "../api";
import { size } from "../format";
import type { BlendInfo } from "../types";
import { FileCheckPanel } from "./FileCheckPanel";
import { Button, Callout, Section, Spinner, useToast } from "./ui";

const ENGINES: Record<string, string> = { BLENDER_EEVEE: "EEVEE", BLENDER_EEVEE_NEXT: "EEVEE", CYCLES: "Cycles", BLENDER_WORKBENCH: "Workbench" };

export function BlendSection({ path, blend, loading, error, onLoad, onClear, clearBlockedReason }: {
  path: string;
  blend: BlendInfo | null;
  loading: boolean;
  error: string | null;
  onLoad: (path: string) => void;
  onClear: () => void;
  clearBlockedReason: string | null; // why Clear is disabled right now, or null if it can be used
}) {
  const toast = useToast();
  const [text, setText] = useState(path);
  useEffect(() => setText(path), [path]);

  const browse = async () => {
    try {
      const picked = await api.pick("blend", text);
      if (picked.path) onLoad(picked.path);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <Section index={1} title="Blender file" hint="The .blend file to render. It's only read, never changed.">
      <div className="path-row">
        <input
          className="input"
          value={text}
          placeholder="C:\path\to\project.blend"
          spellCheck={false}
          onChange={(e) => setText(e.target.value)}
          onBlur={() => text !== path && onLoad(text)}
          onKeyDown={(e) => e.key === "Enter" && onLoad(text)}
        />
        <Button icon={<FolderOpen size={16} />} onClick={browse}>Browse…</Button>
        {(path || text) && (
          <Button variant="ghost" icon={<X size={16} />} onClick={onClear} disabled={!!clearBlockedReason}
                  title={clearBlockedReason ?? "Clear the selected file"}>
            Clear
          </Button>
        )}
      </div>
      {loading && <p className="muted loading-line"><Spinner /> Reading the file with Blender (a few seconds)…</p>}
      {error && <Callout tone="error" title="Couldn't read this file"><pre className="pre-wrap">{error}</pre></Callout>}
      {blend && <BlendFacts blend={blend} />}
      {blend && <FileCheckPanel blend={blend} onRepaired={onLoad} />}
    </Section>
  );
}

function BlendFacts({ blend }: { blend: BlendInfo }) {
  const frames = Math.floor((blend.frame_end - blend.frame_start) / (blend.frame_step || 1)) + 1;
  const fps = blend.fps / (blend.fps_base || 1);
  const pct = blend.resolution_percent;
  const samples = blend.engine === "CYCLES" ? blend.cycles_samples : blend.eevee_samples;
  const facts: [string, string][] = [
    ["Size", `${size(blend.resolution_x, blend.resolution_y)}${pct !== 100 ? ` at ${pct}% (renders ${size(Math.floor(blend.resolution_x * pct / 100), Math.floor(blend.resolution_y * pct / 100))})` : ""}`],
    ["Frames", `${blend.frame_start}-${blend.frame_end} (${frames} frames)`],
    ["Length", `${(frames / fps).toFixed(1)} s at ${Number.isInteger(fps) ? fps : fps.toFixed(2)} fps`],
    ["Engine", `${ENGINES[blend.engine] ?? blend.engine}${samples ? `, ${samples} samples` : ""}`],
    ["Cameras", `${blend.cameras.length}${blend.camera_cuts.length ? `, ${blend.camera_cuts.length} cuts` : ""}`],
    ["Objects", blend.objects.toLocaleString()],
    ["Saved with", blend.file_version ? `Blender ${blend.file_version}` : "-"],
  ];
  return (
    <dl className="facts">
      {facts.map(([k, v]) => (
        <div key={k}>
          <dt>{k}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  );
}
