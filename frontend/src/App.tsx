import { useEffect, useState } from "react";
import { api } from "./api";
import { CreateView } from "./components/CreateView";
import { Header, type Tab } from "./components/Header";
import { HistoryView } from "./components/HistoryView";
import { QueuePanel } from "./components/QueuePanel";
import { SettingsView } from "./components/SettingsView";
import { Callout, useToast } from "./components/ui";
import type { AppSettings } from "./types";
import { useLive } from "./useLive";

export default function App() {
  const toast = useToast();
  const { live, connected } = useLive();
  const [tab, setTab] = useState<Tab>("create");
  const [settings, setSettings] = useState<AppSettings | null>(null);

  useEffect(() => {
    api.settings().then(setSettings).catch((e: Error) => toast(e.message, "error"));
  }, [toast]);

  const queue = live?.queue ?? [];
  const otherBlenders = live?.system.other_blenders ?? 0;

  return (
    <div className="app">
      <Header tab={tab} onTab={setTab} system={live?.system} connected={connected} />
      <main>
        {!connected && (
          <Callout tone="error" title="Can't reach the Render Studio server">
            Is the start.bat window still open? This page reconnects on its own.
          </Callout>
        )}
        {settings && !settings.blender_exe && (
          <Callout tone="warning" title="Blender wasn't found">Set its location in Settings before rendering.</Callout>
        )}
        {otherBlenders > 0 && (
          <Callout tone="warning" title="Blender is open in another window">
            It shares the graphics card and RAM with the render. Close it for faster, more reliable renders.
          </Callout>
        )}
        {/* Create stays mounted so the form keeps its state when switching tabs */}
        <div className="create-layout" hidden={tab !== "create"}>
          <CreateView settings={settings} queue={queue} />
          <QueuePanel queue={queue} />
        </div>
        {tab === "history" && <HistoryView listVersion={live?.list_version} />}
        {tab === "settings" && <SettingsView settings={settings} onSaved={setSettings} />}
      </main>
    </div>
  );
}
