import { useEffect, useState } from "react";
import type { LiveState } from "./types";

/** Live system stats and queue, pushed by the server every second. Reconnects on its own. */
export function useLive(): { live: LiveState | null; connected: boolean } {
  const [live, setLive] = useState<LiveState | null>(null);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    let socket: WebSocket | null = null;
    let retry: number | undefined;
    let stopped = false;

    const connect = () => {
      const protocol = location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(`${protocol}://${location.host}/api/ws`);
      socket.onopen = () => setConnected(true);
      socket.onmessage = (e) => setLive(JSON.parse(e.data));
      socket.onerror = () => socket?.close();
      socket.onclose = () => {
        setConnected(false);
        if (!stopped) retry = window.setTimeout(connect, 1500);
      };
    };
    connect();
    return () => {
      stopped = true;
      window.clearTimeout(retry);
      socket?.close();
    };
  }, []);

  return { live, connected };
}
