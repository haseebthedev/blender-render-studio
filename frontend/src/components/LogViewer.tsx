import { useCallback, useEffect, useRef, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "../api";
import type { Job } from "../types";
import { Button, Modal, Segmented, Spinner } from "./ui";

const NAMES: Record<string, string> = { render: "Render", upscale: "Upscale", cuts: "Camera cuts", interpolate: "Smooth motion", encode: "MP4" };

/** The raw output of Blender / Real-ESRGAN / RIFE for one job. Refreshes itself while the job runs. */
export function LogViewer({ job, live, onClose }: { job: Job; live?: boolean; onClose: () => void }) {
  const [names, setNames] = useState<string[] | null>(null);
  const [name, setName] = useState<string>("");
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const pre = useRef<HTMLPreElement>(null);

  const load = useCallback(async () => {
    try {
      const list = await api.logs(job.id);
      setNames(list);
      const current = name && list.includes(name) ? name : list[list.length - 1];
      if (current) {
        setName(current);
        setText(await api.log(job.id, current));
      }
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [job.id, name]);

  useEffect(() => {
    load();
    if (!live) return;
    const timer = window.setInterval(load, 2000);
    return () => window.clearInterval(timer);
  }, [load, live]);

  useEffect(() => {
    pre.current?.scrollTo({ top: pre.current.scrollHeight });
  }, [text]);

  return (
    <Modal wide title={`Logs: ${job.name}`} onClose={onClose}
           footer={<Button icon={<RefreshCw size={16} />} onClick={load}>Refresh</Button>}>
      {names === null && !error && <p className="muted loading-line"><Spinner /> Loading…</p>}
      {error && <p className="text-danger">{error}</p>}
      {names?.length === 0 && <p className="muted">No logs yet. They appear once a step starts.</p>}
      {names && names.length > 0 && (
        <>
          <Segmented label="Log" value={name} options={names.map((n) => ({ value: n, label: NAMES[n] ?? (n.startsWith("export_") ? `Export ${n.slice(7).replace(/_/g, " ")}` : n) }))} onChange={setName} />
          <pre ref={pre} className="log">{text || "(empty)"}</pre>
        </>
      )}
    </Modal>
  );
}
