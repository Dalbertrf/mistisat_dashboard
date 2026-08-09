import type { TelemetrySample } from "../types/telemetry";

export const API_BASE = import.meta.env.VITE_API_BASE ?? "";
export const RF_CSV_URL = `${API_BASE}/api/telemetry/rf.csv`;
export const CAMERA_LATEST_URL = import.meta.env.VITE_CAMERA_LATEST_URL ?? "http://100.126.69.72:8080/latest";

export async function getLatestTelemetry(): Promise<TelemetrySample | null> {
  const res = await fetch(`${API_BASE}/api/telemetry/latest`);
  return res.json();
}

export async function postCommand(command_type: string, confirmation_token?: string, parameters: Record<string, unknown> = {}) {
  const payload = { command_type, confirmation_token, parameters, source: "UI", transport: "AUTO" };
  console.info("[MISTISAT command] POST /api/commands", payload);
  const res = await fetch(`${API_BASE}/api/commands`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  const result = await res.json();
  console.info("[MISTISAT command] response", result);
  return result;
}

export async function getConfig() {
  const res = await fetch(`${API_BASE}/api/config`);
  return res.json();
}

export async function saveConfig(config: unknown) {
  const res = await fetch(`${API_BASE}/api/config`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config)
  });
  return res.json();
}
