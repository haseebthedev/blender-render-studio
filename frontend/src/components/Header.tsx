import { Clapperboard, Cpu, Gauge, MemoryStick, RotateCcwClock, Settings, Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import type { SystemSnapshot } from "../types";

export type Tab = "create" | "history" | "settings";

const TABS: { id: Tab; label: string; icon: ReactNode }[] = [
  { id: "create", label: "Create", icon: <Sparkles size={16} /> },
  { id: "history", label: "History", icon: <RotateCcwClock size={16} /> },
  { id: "settings", label: "Settings", icon: <Settings size={16} /> },
];

export function Header({ tab, onTab, system, connected }: {
  tab: Tab; onTab: (t: Tab) => void; system: SystemSnapshot | undefined; connected: boolean;
}) {
  return (
    <header className="topbar">
      <div className="topbar-inner">
        <div className="brand">
          <span className="brand-mark"><Clapperboard size={18} /></span>
          <span>Render Studio</span>
        </div>
        <nav className="tabs" aria-label="Pages">
          {TABS.map((t) => (
            <button key={t.id} className={tab === t.id ? "active" : ""} aria-current={tab === t.id ? "page" : undefined} onClick={() => onTab(t.id)}>
              {t.icon}
              <span>{t.label}</span>
            </button>
          ))}
        </nav>
        <SystemStrip system={system} connected={connected} />
      </div>
    </header>
  );
}

function Meter({ icon, label, value, text, title }: { icon: ReactNode; label: string; value: number | null; text: string; title?: string }) {
  const level = value == null ? "" : value > 0.9 ? "high" : value > 0.75 ? "mid" : "";
  return (
    <div className={`meter ${level}`} title={title ?? label}>
      {icon}
      <div className="meter-text">
        <span className="meter-label">{label}</span>
        <span className="meter-value">{text}</span>
      </div>
      <div className="meter-bar"><div style={{ width: `${Math.round((value ?? 0) * 100)}%` }} /></div>
    </div>
  );
}

function SystemStrip({ system, connected }: { system: SystemSnapshot | undefined; connected: boolean }) {
  if (!connected || !system?.time) {
    return <div className="system-strip muted small">{connected ? "Reading PC stats…" : "Not connected"}</div>;
  }
  const gpu = system.gpu;
  const ramUsed = system.ram_total_gb != null && system.ram_free_gb != null ? system.ram_total_gb - system.ram_free_gb : null;
  return (
    <div className="system-strip" aria-label="PC usage">
      {gpu && (
        <>
          <Meter icon={<Gauge size={16} />} label="GPU" value={(gpu.util ?? 0) / 100} text={`${gpu.util ?? 0}%`}
                 title={`${gpu.name}: ${gpu.util ?? 0}% busy, ${gpu.power_w?.toFixed(0) ?? "?"} W, ${gpu.temp_c?.toFixed(0) ?? "?"} °C`} />
          {gpu.mem_used_mb != null && gpu.mem_total_mb != null && (
            <Meter icon={<MemoryStick size={16} />} label="VRAM" value={gpu.mem_used_mb / gpu.mem_total_mb}
                   text={`${(gpu.mem_used_mb / 1024).toFixed(1)}/${(gpu.mem_total_mb / 1024).toFixed(0)} GB`} title="Graphics card memory" />
          )}
        </>
      )}
      {ramUsed != null && (
        <Meter icon={<MemoryStick size={16} />} label="RAM" value={ramUsed / system.ram_total_gb!}
               text={`${ramUsed.toFixed(1)}/${system.ram_total_gb!.toFixed(0)} GB`} title="System memory in use" />
      )}
      {system.cpu != null && <Meter icon={<Cpu size={16} />} label="CPU" value={system.cpu / 100} text={`${Math.round(system.cpu)}%`} />}
    </div>
  );
}
