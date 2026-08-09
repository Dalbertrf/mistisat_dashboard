import { useSyncExternalStore } from "react";
import { API_BASE, getLatestTelemetry } from "../services/api";
import type { EventRecord, ImageRecord, LinkStatus, TelemetrySample, WsMessage } from "../types/telemetry";

interface State {
  telemetry: TelemetrySample | null;
  history: TelemetrySample[];
  events: EventRecord[];
  images: ImageRecord[];
  links: LinkStatus | null;
  connected: boolean;
}

let state: State = {
  telemetry: null,
  history: [],
  events: [],
  images: [],
  links: {
    rf: { online: false, latency_ms: 0, packets: 0, loss: 0 },
    mqtt: { online: false, latency_ms: 0, packets: 0, loss: 0 },
    gsm: { online: false, rssi: 0, operator: "" }
  },
  connected: false
};

const listeners = new Set<() => void>();
let started = false;
let pollStarted = false;
let socket: WebSocket | null = null;
let lastHistoryAppendMs = 0;

function emit() {
  listeners.forEach((listener) => listener());
}

export function useTelemetryStore() {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => state,
    () => state
  );
}

export function connectTelemetryWs() {
  if (!pollStarted) {
    pollStarted = true;
    window.setInterval(pollLatestTelemetry, 1000);
  }
  if (started) return;
  started = true;
  socket = new WebSocket(wsUrl("/ws/telemetry"));
  socket.onopen = () => {
    state = { ...state, connected: true };
    emit();
  };
  socket.onclose = () => {
    state = { ...state, connected: false };
    started = false;
    socket = null;
    emit();
    window.setTimeout(connectTelemetryWs, 1200);
  };
  socket.onmessage = (event) => {
    let message: WsMessage;
    try {
      message = JSON.parse(event.data) as WsMessage;
    } catch {
      return;
    }
    if (message.type === "telemetry_update") {
      applyTelemetry(message.payload);
    }
    if (message.type === "event") state = { ...state, events: [...state.events.slice(-80), message.payload] };
    if (message.type === "image_update") state = { ...state, images: [message.payload, ...state.images.slice(0, 11)] };
    if (message.type === "link_update") state = { ...state, links: mergeLinks(message.payload) };
    if (message.type !== "telemetry_update") emit();
  };
}

function mergeLinks(update: Partial<LinkStatus>): LinkStatus {
  const current = state.links ?? {
    rf: { online: false, latency_ms: 0, packets: 0, loss: 0 },
    mqtt: { online: false, latency_ms: 0, packets: 0, loss: 0 },
    gsm: { online: false, rssi: 0, operator: "" }
  };
  return {
    rf: { ...current.rf, ...(update.rf ?? {}) },
    mqtt: { ...current.mqtt, ...(update.mqtt ?? {}) },
    gsm: { ...current.gsm, ...(update.gsm ?? {}) }
  };
}

function wsUrl(path: string) {
  const base = API_BASE ? new URL(API_BASE, window.location.href) : window.location;
  const proto = base.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${base.host}${path}`;
}

function applyTelemetry(telemetry: TelemetrySample) {
  const now = performance.now();
  const shouldAppendHistory = now - lastHistoryAppendMs >= 500 || telemetry.sequence < (state.telemetry?.sequence ?? 0);
  if (shouldAppendHistory) {
    lastHistoryAppendMs = now;
  }
  state = {
    ...state,
    telemetry,
    history: shouldAppendHistory ? [...state.history.slice(-180), telemetry] : state.history,
    connected: true
  };
  emit();
}

async function pollLatestTelemetry() {
  if (socket?.readyState === WebSocket.OPEN) return;
  try {
    const telemetry = await getLatestTelemetry();
    if (!telemetry || telemetry.sequence === state.telemetry?.sequence) return;
    applyTelemetry(telemetry);
  } catch {
    state = { ...state, connected: false };
    emit();
  }
}
