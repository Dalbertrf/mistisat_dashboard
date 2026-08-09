import React, { useEffect } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import { Download, Maximize2, Settings } from "lucide-react";
import { DashboardPage } from "./pages/DashboardPage";
import { SettingsPage } from "./pages/SettingsPage";
import { RF_CSV_URL } from "./services/api";
import { connectTelemetryWs, useTelemetryStore } from "./stores/telemetryStore";
import "./styles.css";

function Shell() {
  const { telemetry, connected } = useTelemetryStore();
  useEffect(() => connectTelemetryWs(), []);
  const utc = new Date().toISOString().slice(11, 19);
  return (
    <>
      <header className="topbar">
        <div className="brand-mark">MS</div>
        <div className="brand">
          <strong>MISTISAT - ESTACION BASE</strong>
          <span>{telemetry?.mission_id ?? "MISTISAT-SIM-001"} · CubeSat monitoreo y aterrizaje activo</span>
        </div>
        <div className="link-cluster">
          <Status label="RF (SiK)" ok={telemetry?.rf_online || telemetry?.received_via_rf || false} />
          <Status label="MQTT (GSM)" ok={telemetry?.mqtt_connected || telemetry?.received_via_mqtt || false} />
        </div>
        <Metric label="VEHICULO ID" value={telemetry?.vehicle_id ?? 1} />
        <Metric label="BOOT ID" value={telemetry?.boot_id ?? 8372} />
        <Metric label="SECUENCIA" value={telemetry?.sequence ?? 0} />
        <Metric label="TIEMPO MISION" value={formatMission(telemetry?.time_boot_ms ?? 0)} />
        <Metric label="HORA UTC" value={utc} />
        <div className="mode-pill">{connected ? "SIMULACION" : "OFFLINE"}</div>
        <div className="overall">{telemetry?.battery_low ? "WARNING" : "NOMINAL"}</div>
        <a className="icon-btn" href={RF_CSV_URL} download title="Descargar CSV RF">
          <Download size={18} />
        </a>
        <button className="icon-btn" onClick={() => document.documentElement.requestFullscreen()} title="Pantalla completa">
          <Maximize2 size={18} />
        </button>
        <NavLink className="icon-btn" to="/settings" title="Configuracion">
          <Settings size={18} />
        </NavLink>
      </header>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Routes>
    </>
  );
}

function Status({ label, ok }: { label: string; ok: boolean }) {
  return (
    <div className="status">
      <span>{label}</span>
      <b className={ok ? "ok" : "bad"}>{ok ? "CONECTADO" : "SIN LINK"}</b>
      <i className={ok ? "bars on" : "bars"} />
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="top-metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function formatMission(ms: number) {
  const total = Math.floor(ms / 1000);
  const min = Math.floor(total / 60).toString().padStart(2, "0");
  const sec = (total % 60).toString().padStart(2, "0");
  return `00:${min}:${sec}`;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <Shell />
    </BrowserRouter>
  </React.StrictMode>
);
