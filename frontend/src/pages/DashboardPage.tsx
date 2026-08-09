import { Activity, BatteryCharging, Cloud, Crosshair, Gauge, MapPin, Play, RotateCcw, Scissors, Send, Shield, Wind } from "lucide-react";
import type React from "react";
import { useEffect, useMemo, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CubeSatModel, type AttitudeConvention } from "../components/CubeSatModel";
import { Panel } from "../components/Panel";
import { CAMERA_LATEST_URL, getConfig, getLatestTelemetry, postCommand } from "../services/api";
import { useTelemetryStore } from "../stores/telemetryStore";
import type { TelemetrySample } from "../types/telemetry";

const CAMERA_REFRESH_MS = 2000;

const states = [
  "BOOT",
  "SELF_TEST",
  "SAFE",
  "ARMED",
  "ASCENT",
  "FREE_FALL",
  "PARACHUTE_DEPLOY",
  "PARACHUTE_DESCENT",
  "ARMS_DEPLOY",
  "CONTROLLED_DESCENT",
  "LANDED",
  "FAILSAFE",
  "ABORT"
];

export function DashboardPage() {
  const { telemetry: t, history, events, images, links } = useTelemetryStore();
  const [attitudeConvention, setAttitudeConvention] = useState<AttitudeConvention | undefined>();
  const [mapZoom, setMapZoom] = useState(16);
  const [cameraTick, setCameraTick] = useState(() => Date.now());
  const [cameraOnline, setCameraOnline] = useState(false);
  const [baroZeroStatus, setBaroZeroStatus] = useState("");
  const [commandStatus, setCommandStatus] = useState("");
  useEffect(() => {
    getConfig().then((config) => setAttitudeConvention(config.attitude)).catch(() => undefined);
  }, []);
  useEffect(() => {
    const timer = window.setInterval(() => setCameraTick(Date.now()), CAMERA_REFRESH_MS);
    return () => window.clearInterval(timer);
  }, []);
  const chartData = useMemo(
    () => history.map((item) => ({
      seq: item.sequence,
      alt: Number(item.estimated_altitude_m.toFixed(1)),
      baro: Number(item.baro_altitude_relative_m.toFixed(1)),
      vel: Number(item.vertical_speed_mps.toFixed(1)),
      batt: item.battery_percent,
      roll: Number(item.roll_deg.toFixed(1)),
      pitch: Number(item.pitch_deg.toFixed(1)),
      yaw: Number(item.yaw_deg.toFixed(1))
    })),
    [history]
  );
  const analyticsData = useMemo(
    () => history.map((item) => ({
      seq: item.sequence,
      baro: Number(item.baro_altitude_relative_m.toFixed(2)),
      gps: Number(item.gps_altitude_m.toFixed(2)),
      estimated: Number(item.estimated_altitude_m.toFixed(2)),
      gpsRel: Number((item.gps_relative_altitude_m ?? 0).toFixed(2)),
      humidity: Number(item.humidity_pct.toFixed(1)),
      eco2: item.eco2_ppm,
      tvoc: item.tvoc_ppb,
      aqi: item.aqi,
      tempSat: Number((item.internal_temperature_c ?? item.bmp_temperature_c).toFixed(1)),
      tempAmb: Number(item.temperature_c.toFixed(1)),
      voltage: Number(item.battery_voltage_v.toFixed(2)),
      batteryPct: item.battery_percent
    })),
    [history]
  );
  const mapData = useMemo(() => buildMapData(t, history, mapZoom), [t, history, mapZoom]);
  const latestImage = images[0];
  const cameraSrc = `${CAMERA_LATEST_URL}${CAMERA_LATEST_URL.includes("?") ? "&" : "?"}t=${cameraTick}`;
  const fallbackPreview = latestImage ? `url(${latestImage.preview_url})` : undefined;
  const attitudeReadout = {
    roll: applyAttitudeConvention(t?.roll_deg ?? 0, attitudeConvention?.roll_sign, attitudeConvention?.roll_offset_deg),
    pitch: applyAttitudeConvention(t?.pitch_deg ?? 0, attitudeConvention?.pitch_sign, attitudeConvention?.pitch_offset_deg),
    yaw: applyAttitudeConvention(t?.yaw_deg ?? 0, attitudeConvention?.yaw_sign, attitudeConvention?.yaw_offset_deg)
  };
  const armReady = Boolean(t?.bno_valid && t?.baro_reference_valid && ((t?.health_flags ?? 0) & 0b11) === 0);
  const armStatus = t?.armed || t?.flight_state === "ARMED"
    ? "ARMADO"
    : armReady
      ? "LISTO"
      : armBlockReason(t);

  return (
    <main className="dashboard-grid">
      <div className="left-stack">
        <Panel title="ORIENTACION (ATTITUDE)" className="attitude-panel">
          <div className="attitude-body">
            <div className="model-wrap">
              <CubeSatModel telemetry={t} convention={attitudeConvention} />
            </div>
            <div className="attitude-readings">
              <Readout label="ROLL" value={attitudeReadout.roll} unit="deg" color="green" />
              <Readout label="PITCH" value={attitudeReadout.pitch} unit="deg" color="blue" />
              <Readout label="YAW / HEADING" value={attitudeReadout.yaw} unit="deg" color="yellow" />
            </div>
          </div>
        </Panel>
        <Panel title="MOVIMIENTO VERTICAL">
          <KV label="Altitud Baro (rel.)" value={`${fmt(t?.baro_altitude_relative_m)} m`} />
          <KV label="Altitud GPS (AMSL)" value={`${fmt(t?.gps_altitude_m)} m`} />
          <KV label="P0 Baro" value={`${fmt(t?.ground_pressure_pa, 1)} Pa`} accent={t?.baro_reference_valid ?? false} />
          <KV label="Altitud Estimada" value={`${fmt(t?.estimated_altitude_m)} m`} accent />
          <KV label="Velocidad Vertical" value={`${fmt(t?.vertical_speed_mps)} m/s`} />
          <KV label="Velocidad Horizontal" value={`${fmt(t?.ground_speed_mps)} m/s`} />
          <button className="secondary-btn full-width" onClick={() => void sendBaroZero(setBaroZeroStatus)}>
            <RotateCcw size={16} />
            <span>Setear Cero Baro</span>
          </button>
          {baroZeroStatus && <div className="command-note">{baroZeroStatus}</div>}
          <MiniChart data={chartData} keys={["alt", "vel"]} />
        </Panel>
        <Panel title="POSICION (GPS)">
          <KV label="Latitud" value={formatCoord(t?.latitude_deg, "lat")} />
          <KV label="Longitud" value={formatCoord(t?.longitude_deg, "lon")} />
          <KV label="Altitud GPS" value={`${fmt(t?.gps_altitude_m)} m`} />
          <div className="gps-status">
            <div>
              <span>SATELITES VISTOS</span>
              <strong>{t?.satellites ?? 0}</strong>
            </div>
            <div>
              <span>FIX GPS</span>
              <strong>{t?.fix_type ?? "-"}</strong>
            </div>
            <div>
              <span>HDOP</span>
              <strong>{t?.hdop ?? "-"}</strong>
            </div>
          </div>
          <div className="satellite-bars" aria-label="Satelites GPS">
            {Array.from({ length: 14 }).map((_, index) => (
              <i key={index} className={index < (t?.satellites ?? 0) ? "seen" : ""} />
            ))}
          </div>
          <KV label="Fix" value={t?.fix_type ?? "-"} accent />
        </Panel>
      </div>

      <div className="center-stack">
        <Panel title="MAPA EN TIEMPO REAL" className="map-panel">
          <div className={mapData.valid ? "map-live" : "map-live no-fix"}>
            <div className="map-tiles">
              {mapData.tiles.map((tile) => (
                <img
                  key={`${tile.x}-${tile.y}-${tile.z}`}
                  className="osm-tile"
                  src={`https://tile.openstreetmap.org/${tile.z}/${tile.x}/${tile.y}.png`}
                  alt=""
                  style={{ left: tile.left, top: tile.top }}
                  draggable={false}
                />
              ))}
            </div>
            <svg className="track" viewBox="0 0 1000 430">
              {mapData.path.length > 1 && <polyline points={mapData.path.map((point) => `${point.x},${point.y}`).join(" ")} />}
              {mapData.valid && (
                <g className="vehicle-marker" transform={`translate(500,215) rotate(${t?.yaw_deg ?? 0})`}>
                  <circle cx="0" cy="0" r="18" />
                  <polygon points="0,-24 13,16 0,8 -13,16" />
                </g>
              )}
              {mapData.path.slice(-12).map((point, index, points) => (
                <circle key={`${point.x}-${point.y}-${index}`} cx={point.x} cy={point.y} r={index === points.length - 1 ? 5 : 3} className="marker" />
              ))}
            </svg>
            <div className="map-crosshair" />
            <div className="map-zoom">
              <button onClick={() => setMapZoom((zoom) => Math.min(19, zoom + 1))} title="Acercar">+</button>
              <strong>{mapZoom}</strong>
              <button onClick={() => setMapZoom((zoom) => Math.max(13, zoom - 1))} title="Alejar">-</button>
            </div>
            <div className="compass" style={{ transform: `rotate(${t?.yaw_deg ?? 0}deg)` }}>N</div>
            {!mapData.valid && <div className="map-empty">Esperando coordenadas GPS validas</div>}
            <div className="map-footer">
              <span>Lat: {formatCoord(t?.latitude_deg, "lat")}</span>
              <span>Lon: {formatCoord(t?.longitude_deg, "lon")}</span>
              <span>Distancia: {mapData.distanceM !== null ? `${fmt(mapData.distanceM, 0)} m` : "-"}</span>
              <span>Rumbo: {fmt(t?.course_deg, 0)} deg</span>
              <span>Altitud: {fmt(t?.estimated_altitude_m)} m</span>
            </div>
          </div>
        </Panel>
        <Panel title="ESTADO DE SISTEMAS">
          <div className="systems-grid">
            <System icon={<BatteryCharging />} label="BATERIA" value={`${fmt(t?.battery_voltage_v, 2)} V`} sub={`${t?.battery_percent ?? 0}%`} ok={!t?.battery_low} />
            <System icon={<MapPin />} label="GPS" value={t?.fix_type ?? "NO_FIX"} sub={`${t?.satellites ?? 0} sats · HDOP ${t?.hdop ?? "-"}`} ok={t?.gps_valid ?? false} />
            <System icon={<Gauge />} label="BAROMETRO" value={`${fmt((t?.pressure_pa ?? 101200) / 100, 1)} hPa`} sub={`${fmt(t?.internal_temperature_c ?? t?.bmp_temperature_c)} C int.`} ok />
            <System
              icon={<Crosshair />}
              label="BNO055"
              value={t?.bno_valid ? "OK" : "NO"}
              sub={`S:${t?.bno_sys_cal ?? 0} G:${t?.bno_gyro_cal ?? 0} A:${t?.bno_accel_cal ?? 0} M:${t?.bno_mag_cal ?? 0}`}
              ok={t?.bno_valid ?? false}
            />
            <System icon={<Cloud />} label="MQTT" value={t?.mqtt_connected ? "CONECTADO" : "OFFLINE"} sub={`${links?.mqtt.latency_ms ?? 0} ms`} ok={t?.mqtt_connected ?? false} />
            <System icon={<Activity />} label="RF" value={t?.rf_online ? "CONECTADO" : "OFFLINE"} sub={`${links?.rf.latency_ms ?? 0} ms`} ok={t?.rf_online ?? false} />
          </div>
        </Panel>
      </div>

      <div className="right-stack">
        <Panel title="COMANDOS">
          <div className="command-grid">
            <Cmd icon={<Play />} label="ARMAR" token="ARMAR" type="ARM" telemetry={t} setStatus={setCommandStatus} />
            <Cmd icon={<Shield />} label="DESARMAR" token="DESARMAR" type="DISARM" telemetry={t} setStatus={setCommandStatus} />
            <Cmd icon={<Wind />} label="LIBERAR PARACAIDAS" token="LIBERAR" type="PARACHUTE_RELEASE" telemetry={t} setStatus={setCommandStatus} />
            <Cmd icon={<Scissors />} label="ACTIVAR CORTADOR" token="CORTAR" type="CUTTER_ACTIVATE" telemetry={t} setStatus={setCommandStatus} />
            <Cmd icon={<Send />} label="ABRIR BRAZOS" token="ABRIR" type="ARMS_OPEN" telemetry={t} setStatus={setCommandStatus} />
            <Cmd icon={<Send />} label="CERRAR BRAZOS" token="CERRAR" type="ARMS_CLOSE" telemetry={t} setStatus={setCommandStatus} />
          </div>
          {commandStatus && <div className="command-note">{commandStatus}</div>}
          <div className="servo-slider">
            <span>0 deg</span>
            <input type="range" min="0" max="180" value={t?.servo_angle_deg ?? 180} readOnly />
            <strong>{t?.servo_angle_deg ?? 180} deg</strong>
          </div>
        </Panel>
        <Panel title="ESTADO MISION">
          <KV label="Preparado ARM" value={armStatus} accent={armReady || Boolean(t?.armed)} />
          <div className="state-list">
            {states.map((state) => (
              <span key={state} className={t?.flight_state === state ? "active" : ""}>{state}</span>
            ))}
          </div>
        </Panel>
        <Panel title="ESTADO ACTUADORES">
          <KV label="Paracaidas" value={t?.parachute_state ?? "-"} accent />
          <KV label="Brazos" value={t?.arms_state ?? "-"} accent />
          <KV label="Cortador" value={t?.cutter_state ?? "-"} />
          <div className="motor-grid">
            {[
              ["M1", t?.motor1_us, "GPIO3"],
              ["M2", t?.motor2_us, "GPIO4"],
              ["M3", t?.motor3_us, "GPIO5"],
              ["M4", t?.motor4_us, "GPIO2"]
            ].map(([name, pwm, meta]) => (
              <div className={t?.motors_armed ? "motor active" : "motor"} key={name}>
                <b>{name}</b>
                <span>{meta}</span>
                <strong>{pwm ?? 1000} us</strong>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      <Panel title="GRAFICAS DE MISION" className="analytics-wide">
        <div className="analytics-grid">
          <TelemetryChart
            title="Alturas"
            subtitle={`Baro ${fmt(t?.baro_altitude_relative_m)} m | GPS ${fmt(t?.gps_altitude_m)} m | Est ${fmt(t?.estimated_altitude_m)} m`}
            data={analyticsData}
            unit="m"
            lines={[
              { key: "baro", name: "Baro rel.", color: "#78d64b" },
              { key: "gps", name: "GPS AMSL", color: "#34a3ff" },
              { key: "estimated", name: "Estimada", color: "#ffbf1f" }
            ]}
          />
          <TelemetryChart
            title="Ambientales"
            subtitle={`HR ${fmt(t?.humidity_pct)}% | eCO2 ${fmt(t?.eco2_ppm, 0)} ppm | TVOC ${fmt(t?.tvoc_ppb, 0)} ppb | AQI ${fmt(t?.aqi, 0)}`}
            data={analyticsData}
            unit=""
            lines={[
              { key: "humidity", name: "Humedad %", color: "#34a3ff" },
              { key: "eco2", name: "eCO2 ppm", color: "#78d64b" },
              { key: "tvoc", name: "TVOC ppb", color: "#ffbf1f" },
              { key: "aqi", name: "AQI", color: "#ff4d3d" }
            ]}
          />
          <TelemetryChart
            title="Temperaturas"
            subtitle={`Amb ${fmt(t?.temperature_c)} C | Sat ${fmt(t?.internal_temperature_c ?? t?.bmp_temperature_c)} C`}
            data={analyticsData}
            unit="C"
            lines={[
              { key: "tempAmb", name: "Ambiente", color: "#ff4d3d" },
              { key: "tempSat", name: "Satelite", color: "#ffbf1f" }
            ]}
          />
          <TelemetryChart
            title="Energia"
            subtitle={`${fmt(t?.battery_voltage_v, 2)} V | ${fmt(t?.battery_percent, 0)}%`}
            data={analyticsData}
            unit=""
            lines={[
              { key: "voltage", name: "Voltaje V", color: "#78d64b" },
              { key: "batteryPct", name: "Bateria %", color: "#34a3ff" }
            ]}
          />
        </div>
      </Panel>
      <Panel title="IMAGEN Y DETECCION MINERIA (RPI)" className="camera-wide">
        <div className="image-panel">
          <div className={cameraOnline ? "preview live-camera" : "preview"} style={{ backgroundImage: cameraOnline ? undefined : fallbackPreview }}>
            <img
              className="live-preview-image"
              src={cameraSrc}
              alt="Camara RPI"
              draggable={false}
              onLoad={() => setCameraOnline(true)}
              onError={() => setCameraOnline(false)}
            />
            {!cameraOnline && !latestImage && "Esperando imagen"}
          </div>
          <div>
            <KV label="Fuente" value={cameraOnline ? "Camara Tailscale" : "Registro imagen"} accent={cameraOnline} />
            <KV label="ID" value={cameraOnline ? "LIVE" : latestImage?.image_id ?? "IMG_000000"} />
            <KV label="Score mineria" value={`${(((latestImage?.mining_score ?? 0) * 100)).toFixed(1)}%`} accent />
            <KV label="Vegetacion" value={`${latestImage?.vegetation_pct ?? 0}%`} />
            <KV label="Suelo expuesto" value={`${latestImage?.exposed_soil_pct ?? 0}%`} />
          </div>
        </div>
      </Panel>
      <Panel title="EVENTOS RECIENTES">
        <div className="event-log">
          {events.slice().reverse().map((event) => (
            <div key={event.id}>
              <time>{new Date(event.timestamp).toLocaleTimeString()}</time>
              <b className={event.severity.toLowerCase()}>{event.severity}</b>
              <span>{event.description}</span>
            </div>
          ))}
        </div>
      </Panel>
    </main>
  );
}

function Cmd({
  icon,
  label,
  type,
  token,
  telemetry,
  setStatus
}: {
  icon: React.ReactNode;
  label: string;
  type: string;
  token: string;
  telemetry: TelemetrySample | null | undefined;
  setStatus: (value: string) => void;
}) {
  const needsPrompt = true;
  return (
    <button className="command" onClick={() => void sendDashboardCommand(type, label, token, needsPrompt, telemetry, setStatus)}>
      {icon}
      <span>{label}</span>
    </button>
  );
}

async function sendDashboardCommand(
  type: string,
  label: string,
  token: string,
  needsPrompt: boolean,
  telemetry: TelemetrySample | null | undefined,
  setStatus: (value: string) => void
) {
  const confirmation = needsPrompt ? window.prompt(`Escribe ${token} para confirmar ${label}`) ?? undefined : undefined;
  if (needsPrompt && confirmation?.trim().toUpperCase() !== token) {
    setStatus(`${label}: confirmacion cancelada`);
    window.setTimeout(() => setStatus(""), 5000);
    return;
  }

  if (type === "ARM" && !isArmReady(telemetry)) {
    setStatus(`ARMAR no listo: ${armBlockReason(telemetry)}`);
    window.setTimeout(() => setStatus(""), 7000);
    return;
  }

  setStatus(`${label}: enviando comando...`);
  try {
    const result = await postCommand(type, needsPrompt ? token : confirmation);
    setStatus(`${label}: ${result.status}${result.ack_message ? ` - ${result.ack_message}` : ""}`);
    if (type === "ARM") {
      window.setTimeout(async () => {
        try {
          const latest = await getLatestTelemetry();
          if (latest?.flight_state === "ARMED" || latest?.armed) {
            setStatus("ARMAR confirmado: estado ARMED, mision lista");
          } else {
            setStatus(`ARMAR enviado pero no armado: estado ${latest?.flight_state ?? "sin telemetria"} (${armBlockReason(latest)})`);
          }
        } catch {
          setStatus("ARMAR enviado, sin telemetria para confirmar");
        }
      }, 1200);
    } else if (type === "DISARM") {
      window.setTimeout(async () => {
        try {
          const latest = await getLatestTelemetry();
          if (latest?.flight_state === "SAFE" && !latest?.armed) {
            setStatus("DESARMAR confirmado: estado SAFE, motores detenidos");
          } else {
            setStatus(`DESARMAR enviado pero no confirmado: estado ${latest?.flight_state ?? "sin telemetria"}`);
          }
        } catch {
          setStatus("DESARMAR enviado, sin telemetria para confirmar");
        }
      }, 1200);
    }
  } catch {
    setStatus(`${label}: error enviando comando`);
  }
  window.setTimeout(() => setStatus(""), type === "ARM" || type === "DISARM" ? 9000 : 6000);
}

function isArmReady(t: TelemetrySample | null | undefined) {
  return Boolean(t?.bno_valid && t?.baro_reference_valid && ((t?.health_flags ?? 0) & 0b11) === 0);
}

function armBlockReason(t: TelemetrySample | null | undefined) {
  if (!t) return "sin telemetria";
  if (!t.bno_valid || ((t.health_flags ?? 0) & 1) !== 0) return "BNO no listo";
  if (((t.health_flags ?? 0) & 2) !== 0) return "BMP no listo";
  if (!t.baro_reference_valid || ((t.health_flags ?? 0) & 4) !== 0) return "cero barometrico no listo";
  return `estado ${t.flight_state}`;
}

async function sendBaroZero(setStatus: (value: string) => void) {
  setStatus("Enviando BARO_ZERO...");
  try {
    const result = await postCommand("BARO_ZERO");
    setStatus(`${result.status}: ${result.ack_message ?? "comando procesado"}`);
  } catch {
    setStatus("ERROR: no se pudo enviar BARO_ZERO");
  }
  window.setTimeout(() => setStatus(""), 6000);
}

function KV({ label, value, accent = false }: { label: string; value: React.ReactNode; accent?: boolean }) {
  return (
    <div className="kv">
      <span>{label}</span>
      <strong className={accent ? "accent" : ""}>{value}</strong>
    </div>
  );
}

function Readout({ label, value, unit, color }: { label: string; value: number; unit: string; color: string }) {
  return (
    <div className={`readout ${color}`}>
      <span>{label}</span>
      <strong>{fmt(value)}</strong>
      <small>{unit}</small>
    </div>
  );
}

function TelemetryChart({
  title,
  subtitle,
  data,
  lines,
  unit
}: {
  title: string;
  subtitle: string;
  data: Record<string, number>[];
  lines: { key: string; name: string; color: string }[];
  unit: string;
}) {
  return (
    <div className="chart-card">
      <div className="chart-head">
        <strong>{title}</strong>
        <span>{subtitle}</span>
      </div>
      <ResponsiveContainer width="100%" height={190}>
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -8 }}>
          <CartesianGrid stroke="#1d2a38" strokeDasharray="3 4" />
          <XAxis dataKey="seq" hide />
          <YAxis tick={{ fill: "#aeb7c2", fontSize: 11 }} width={42} />
          <Tooltip
            contentStyle={{ background: "#071018", border: "1px solid #263849", borderRadius: 4 }}
            labelFormatter={(value) => `Seq ${value}`}
            formatter={(value, name) => [`${Number(value).toFixed(1)} ${unit}`.trim(), name]}
          />
          <Legend wrapperStyle={{ color: "#aeb7c2", fontSize: 11 }} />
          {lines.map((line) => (
            <Line key={line.key} type="monotone" dataKey={line.key} name={line.name} stroke={line.color} dot={false} strokeWidth={2.4} isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function MiniChart({ data, keys }: { data: Record<string, number>[]; keys: string[] }) {
  return (
    <div className="mini-chart">
      <ResponsiveContainer width="100%" height={96}>
        <LineChart data={data}>
          {keys.map((key, index) => (
            <Line key={key} dataKey={key} stroke={index === 0 ? "#78d64b" : "#ffbf1f"} dot={false} strokeWidth={2} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function System({ icon, label, value, sub, ok }: { icon: React.ReactNode; label: string; value: string; sub: string; ok: boolean }) {
  return (
    <div className="system-card">
      {icon}
      <span>{label}</span>
      <strong className={ok ? "ok" : "bad"}>{value}</strong>
      <small>{sub}</small>
    </div>
  );
}

function fmt(value: number | undefined, digits = 1) {
  return Number(value ?? 0).toFixed(digits);
}

function applyAttitudeConvention(value: number, sign = 1, offset = 0) {
  return value * sign + offset;
}

function formatCoord(value: number | undefined, axis: "lat" | "lon") {
  if (!Number.isFinite(value) || value === undefined) return "-";
  const suffix = axis === "lat" ? (value >= 0 ? "N" : "S") : (value >= 0 ? "E" : "W");
  return `${Math.abs(value).toFixed(6)} ${suffix}`;
}

function isValidCoordinate(lat?: number, lon?: number) {
  return (
    Number.isFinite(lat) &&
    Number.isFinite(lon) &&
    Math.abs(lat ?? 0) <= 90 &&
    Math.abs(lon ?? 0) <= 180 &&
    !(Math.abs(lat ?? 0) < 0.000001 && Math.abs(lon ?? 0) < 0.000001)
  );
}

function buildMapData(telemetry: TelemetrySample | null, history: TelemetrySample[], zoom: number) {
  const width = 1000;
  const height = 430;
  const current = telemetry && telemetry.gps_valid && isValidCoordinate(telemetry.latitude_deg, telemetry.longitude_deg)
    ? { lat: telemetry.latitude_deg, lon: telemetry.longitude_deg }
    : null;
  const fallback = [...history].reverse().find((item) => item.gps_valid && isValidCoordinate(item.latitude_deg, item.longitude_deg));
  const center = current ?? (fallback ? { lat: fallback.latitude_deg, lon: fallback.longitude_deg } : null);
  if (!center) {
    return { valid: false, tiles: [], path: [], distanceM: null as number | null };
  }

  const centerWorld = latLonToWorld(center.lat, center.lon, zoom);
  const centerTileX = Math.floor(centerWorld.x / 256);
  const centerTileY = Math.floor(centerWorld.y / 256);
  const tiles = [];
  for (let dy = -2; dy <= 2; dy++) {
    for (let dx = -2; dx <= 2; dx++) {
      const x = centerTileX + dx;
      const y = centerTileY + dy;
      tiles.push({
        x,
        y,
        z: zoom,
        left: width / 2 + x * 256 - centerWorld.x,
        top: height / 2 + y * 256 - centerWorld.y
      });
    }
  }

  const validHistory = history
    .filter((item) => item.gps_valid && isValidCoordinate(item.latitude_deg, item.longitude_deg))
    .slice(-120);
  const path = validHistory
    .map((item) => {
      const world = latLonToWorld(item.latitude_deg, item.longitude_deg, zoom);
      return { x: width / 2 + world.x - centerWorld.x, y: height / 2 + world.y - centerWorld.y };
    })
    .filter((point) => point.x >= -40 && point.x <= width + 40 && point.y >= -40 && point.y <= height + 40);
  const first = validHistory[0];
  const distanceM = first ? haversineMeters(first.latitude_deg, first.longitude_deg, center.lat, center.lon) : null;
  return { valid: Boolean(current), tiles, path, distanceM };
}

function latLonToWorld(lat: number, lon: number, zoom: number) {
  const sinLat = Math.sin((lat * Math.PI) / 180);
  const scale = 256 * 2 ** zoom;
  return {
    x: ((lon + 180) / 360) * scale,
    y: (0.5 - Math.log((1 + sinLat) / (1 - sinLat)) / (4 * Math.PI)) * scale
  };
}

function haversineMeters(lat1: number, lon1: number, lat2: number, lon2: number) {
  const radiusM = 6371000;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLon / 2) ** 2;
  return 2 * radiusM * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}
