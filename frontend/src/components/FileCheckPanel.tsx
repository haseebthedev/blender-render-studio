import { useState } from "react";
import { CircleCheck, CircleX, FolderOpen, Info, ShieldCheck, TriangleExclamationPoint, Wrench } from "lucide-react";
import { api } from "../api";
import { fileName, fileStem } from "../format";
import type { BlendInfo, FileCheck, RepairResult } from "../types";
import { Button, Field, Modal, Spinner, useToast } from "./ui";

const LEVEL_ICON = {
  error: <CircleX size={18} />,
  warning: <TriangleExclamationPoint size={18} />,
  info: <Info size={18} />,
};

/** Results of the automatic file check, shown under the Blender file. */
export function FileCheckPanel({ blend, onRepaired }: { blend: BlendInfo; onRepaired: (path: string) => void }) {
  const checks = blend.checks ?? [];
  const [repairing, setRepairing] = useState(false);

  if (!checks.length) {
    return (
      <div className="check-ok">
        <ShieldCheck size={18} /> File check passed: no broken meshes, missing files or setup problems.
      </div>
    );
  }

  const errors = checks.filter((c) => c.level === "error").length;
  const warnings = checks.filter((c) => c.level === "warning").length;
  const summary = [
    errors && `${errors} will make the render fail`,
    warnings && `${warnings} will make it look wrong`,
    checks.length - errors - warnings && `${checks.length - errors - warnings} good to know`,
  ].filter(Boolean).join(" · ");
  const fixable = checks.some((c) => c.fix);

  return (
    <div className="file-check">
      <div className="file-check-head">
        <div>
          <strong>File check</strong>
          <span className="muted small"> &middot; {summary}</span>
        </div>
        {fixable && (
          <Button size="sm" variant={errors ? "primary" : "secondary"} icon={<Wrench size={14} />} onClick={() => setRepairing(true)}>
            Repair a copy…
          </Button>
        )}
      </div>
      <ul className="checks">
        {checks.map((c) => <CheckRow key={c.id} check={c} />)}
      </ul>
      {repairing && <RepairModal blend={blend} onClose={() => setRepairing(false)} onRepaired={onRepaired} />}
    </div>
  );
}

function CheckRow({ check }: { check: FileCheck }) {
  return (
    <li className={`check check-${check.level}`}>
      <span className="check-icon">{LEVEL_ICON[check.level]}</span>
      <details className="check-body" open={check.level === "error"}>
        <summary>
          <strong>{check.title}</strong>
          <span className="muted"> {check.detail}</span>
        </summary>
        {check.items.length > 0 && (
          <ul className="check-items">
            {check.items.map((item) => <li key={item}>{item}</li>)}
          </ul>
        )}
        {check.how && <p className="check-how"><strong>What to do:</strong> {check.how}</p>}
      </details>
    </li>
  );
}

function RepairModal({ blend, onClose, onRepaired }: {
  blend: BlendInfo; onClose: () => void; onRepaired: (path: string) => void;
}) {
  const toast = useToast();
  const checks = blend.checks ?? [];
  const meshes = checks.find((c) => c.id === "broken_meshes");
  const relinkable = checks.filter((c) => c.fix === "relink");
  const [folder, setFolder] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<RepairResult | null>(null);
  const copyName = `${fileStem(blend.path).replace(/_repaired$/, "")}_repaired.blend`;

  const close = () => {
    if (busy) return;
    if (result) onRepaired(result.output); // switch the job to the repaired copy
    onClose();
  };

  const browse = async () => {
    try {
      const picked = await api.pick("folder", folder || blend.path);
      if (picked.path) setFolder(picked.path);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const repair = async () => {
    setBusy(true);
    try {
      setResult(await api.repair(blend.path, folder.trim() || undefined));
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={result ? "Repaired copy saved" : "Repair a copy"}
      onClose={close}
      footer={result ? (
        <Button variant="primary" onClick={close}>Use the repaired copy</Button>
      ) : (
        <>
          <Button variant="ghost" onClick={close} disabled={busy}>Cancel</Button>
          <Button variant="primary" icon={<Wrench size={16} />} loading={busy} disabled={!meshes && !folder.trim()} onClick={repair}>
            Repair
          </Button>
        </>
      )}
    >
      {result ? (
        <RepairSummary result={result} />
      ) : (
        <>
          <p>
            Saves a fixed copy as <strong>{copyName}</strong> next to the original. <strong>The original file isn't changed.</strong>
          </p>
          {meshes && (
            <div className="repair-item">
              <CircleCheck size={18} className="text-success" />
              <div>
                <strong>Fix {meshes.title}</strong>
                <div className="muted small">
                  Removes only the broken faces, so these objects may lose some faces. Check them in Blender afterwards.
                </div>
              </div>
            </div>
          )}
          {relinkable.length > 0 && (
            <Field
              label={`Look for the missing files in a folder${meshes ? " (optional)" : ""}`}
              hint="Blender searches this folder and all its subfolders by file name."
            >
              <div className="path-row">
                <input className="input" value={folder} spellCheck={false} placeholder="e.g. the project's textures or audio folder"
                       onChange={(e) => setFolder(e.target.value)} />
                <Button icon={<FolderOpen size={16} />} onClick={browse}>Browse…</Button>
              </div>
            </Field>
          )}
          {busy && (
            <p className="muted loading-line">
              <Spinner /> Opening the file, repairing and saving the copy. Big files can take a minute…
            </p>
          )}
        </>
      )}
    </Modal>
  );
}

function RepairSummary({ result }: { result: RepairResult }) {
  const { meshes, relinked, still_missing } = result.result;
  const remaining = (result.info.checks ?? []).filter((c) => c.level === "error");
  return (
    <>
      <p>Saved <strong>{fileName(result.output)}</strong> next to the original.</p>
      <ul className="repair-list">
        {meshes.map((m) => (
          <li key={m.mesh}>
            {m.fixed ? <CircleCheck size={16} className="text-success" /> : <CircleX size={16} className="text-danger" />}
            <span>
              {m.objects.join(", ") || m.mesh}: {m.fixed ? "fixed" : "could not be fully fixed"} ({m.faces_before} &rarr; {m.faces_after} faces)
            </span>
          </li>
        ))}
        {relinked.map((f) => (
          <li key={`${f.kind}:${f.name}`}>
            <CircleCheck size={16} className="text-success" />
            <span>Found {f.kind} '{f.name}'</span>
          </li>
        ))}
        {still_missing.length > 0 && (
          <li>
            <Info size={16} />
            <span>{still_missing.length} file{still_missing.length > 1 ? "s are" : " is"} still missing</span>
          </li>
        )}
      </ul>
      {remaining.length ? (
        <p className="text-danger">Still not safe to render: {remaining.map((c) => c.title).join("; ")}.</p>
      ) : (
        <p className="text-success">The copy passed the check: nothing left that would make the render fail.</p>
      )}
    </>
  );
}
