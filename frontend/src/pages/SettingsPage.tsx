import { Crosshair, Play, RotateCcw, Save, SlidersHorizontal, Square, TestTube2 } from "lucide-react";
import type React from "react";
import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import { MotorLayoutDiagram } from "../components/MotorLayoutDiagram";
import { getConfig, postCommand, saveConfig } from "../services/api";
import { useTelemetryStore } from "../stores/telemetryStore";

export function SettingsPage() {
  const { telemetry } = useTelemetryStore();
  const [config, setConfig] = useState<any>(null);
  const [saved, setSaved] = useState(false);
  const [servoDeg, setServoDeg] = useState(180);
  const [motorSpeedPct, setMotorSpeedPct] = useState(10);
  const [commandMessage, setCommandMessage] = useState("");
  const [commandBusy, setCommandBusy] = useState(false);

  useEffect(() => {
    getConfig()
      .then((loadedConfig) => setConfig({
        ...defaultConfig,
        ...loadedConfig,
        attitude: { ...defaultConfig.attitude, ...loadedConfig.attitude },
        control: { ...defaultConfig.control, ...loadedConfig.control },
        mission_detection: { ...defaultConfig.mission_detection, ...loadedConfig.mission_detection }
      }))
      .catch(() => setConfig(defaultConfig));
  }, []);

  if (!config) return <main className="settings-page">Cargando configuracion...</main>;

  const update = (path: string, value: unknown) => {
    const parts = path.split(".");
    setConfig((current: any) => {
      const copy = structuredClone(current);
      let cursor = copy;
      for (const part of parts.slice(0, -1)) cursor = cursor[part];
      cursor[parts[parts.length - 1]] = value;
      return copy;
    });
  };

  const sendCommand = async (command_type: string, parameters: Record<string, unknown> = {}, token?: string) => {
    setCommandBusy(true);
    setCommandMessage(`Enviando ${command_type}...`);
    try {
      const result = await postCommand(command_type, token, parameters);
      setCommandMessage(`${result.command_type}: ${result.status}${result.ack_message ? ` - ${result.ack_message}` : ""}`);
    } catch (error) {
      const message = error instanceof Error ? error.message : "error desconocido";
      console.error("[MISTISAT command] failed", error);
      setCommandMessage(`${command_type}: ERROR - ${message}`);
    } finally {
      setCommandBusy(false);
      window.setTimeout(() => setCommandMessage(""), 8000);
    }
  };

  const saveSettings = async (nextConfig = config) => {
    const savedConfig = await saveConfig(nextConfig);
    setConfig(savedConfig);
    setSaved(true);
    window.setTimeout(() => setSaved(false), 1800);
    return savedConfig;
  };

  const enableMaintenance = async () => {
    const nextConfig = { ...config, maintenance_mode: true };
    setConfig(nextConfig);
    setCommandMessage("Activando modo mantenimiento...");
    await saveSettings(nextConfig);
    setCommandMessage("Modo mantenimiento activo. ESC habilitados para prueba.");
    window.setTimeout(() => setCommandMessage(""), 5000);
  };

  const applyPidAxis = (axis: "ROLL" | "PITCH" | "YAW") => {
    const key = axis.toLowerCase();
    const pid = config.control[key];
    return sendCommand("SET_PID_CONFIG", { axis, kp: Number(pid.kp), ki: Number(pid.ki), kd: Number(pid.kd) });
  };

  const applyDescentConfig = () => sendCommand("SET_DESCENT_CONFIG", {
    target_descent_mps: Number(config.control.target_descent_mps),
    base_descent_us: Number(config.control.base_descent_us),
    descent_kd_us_per_mps: Number(config.control.descent_kd_us_per_mps),
    max_descent_assist_us: Number(config.control.max_descent_assist_us),
    motor_max_us: Number(config.control.motor_max_us)
  });

  const applyMissionConfig = () => sendCommand("SET_MISSION_CONFIG", {
    parachute_release_deg: Number(config.servo.parachute_release_deg),
    arms_open_deg: Number(config.servo.arms_open_deg),
    arms_closed_deg: Number(config.servo.arms_closed_deg),
    freefall_accel_threshold_g: Number(config.mission_detection.freefall_accel_threshold_g),
    parachute_verify_timeout_ms: Number(config.mission_detection.parachute_verify_timeout_ms),
    landing_altitude_m: Number(config.mission_detection.landing_altitude_m),
    landing_speed_mps: Number(config.mission_detection.landing_speed_mps)
  });

  const applyTrimConfig = () => sendCommand("SET_TRIM_CONFIG", {
    m1_trim_us: Number(config.control.m1_trim_us),
    m2_trim_us: Number(config.control.m2_trim_us),
    m3_trim_us: Number(config.control.m3_trim_us),
    m4_trim_us: Number(config.control.m4_trim_us)
  });

  const saveAndApplyTrimConfig = async () => {
    await saveSettings();
    await applyTrimConfig();
  };

  const saveAndApplyDescentConfig = async () => {
    await saveSettings();
    await applyDescentConfig();
  };

  const saveAndApplyMissionConfig = async () => {
    await saveSettings();
    await applyMissionConfig();
  };

  const bno = {
    sys: telemetry?.bno_sys_cal ?? 0,
    gyro: telemetry?.bno_gyro_cal ?? 0,
    accel: telemetry?.bno_accel_cal ?? 0,
    mag: telemetry?.bno_mag_cal ?? 0
  };
  const bnoReady = bno.sys >= 3 && bno.gyro >= 3 && bno.accel >= 3 && bno.mag >= 3;

  return (
    <main className="settings-page">
      <div className="settings-head">
        <div>
          <h1>Configuracion MISTISAT</h1>
          <p>Parametros locales, enlaces, actuadores, calibracion y seguridad.</p>
        </div>
        <NavLink to="/" className="secondary-btn">Volver al dashboard</NavLink>
        <button
          className="primary-btn"
          onClick={() => void saveSettings()}
        >
          <Save size={16} /> {saved ? "Guardado" : "Guardar"}
        </button>
      </div>

      {commandMessage && <div className="settings-banner">{commandMessage}</div>}

      <div className="settings-grid">
        <Section title="General">
          <Field label="Nombre estacion" value={config.station_name} onChange={(v) => update("station_name", v)} />
          <Field label="Mission ID" value={config.mission_id} onChange={(v) => update("mission_id", v)} />
          <Field label="Vehicle ID" type="number" value={config.vehicle_id} onChange={(v) => update("vehicle_id", Number(v))} />
          <Toggle label="Modo simulacion" checked={config.simulator.enabled} onChange={(v) => update("simulator.enabled", v)} />
          <Field label="Refresco Hz" type="number" value={config.refresh_hz} onChange={(v) => update("refresh_hz", Number(v))} />
        </Section>

        <Section title="RF / Puerto serie">
          <Toggle label="Habilitar RF" checked={config.serial.enabled} onChange={(v) => update("serial.enabled", v)} />
          <Field label="Puerto COM" value={config.serial.port} onChange={(v) => update("serial.port", v)} />
          <Field label="Baudrate" type="number" value={config.serial.baudrate} onChange={(v) => update("serial.baudrate", Number(v))} />
          <Field label="Timeout s" type="number" value={config.serial.timeout_s} onChange={(v) => update("serial.timeout_s", Number(v))} />
          <button type="button" className="secondary-btn"><TestTube2 size={15} /> Probar puerto</button>
        </Section>

        <Section title="Trama RF dashboard">
          <p className="hint">Campos a 10 Hz: roll, pitch, yaw, bateria, ambiente RPI, presion, altitud barometrica, latitud, longitud, altitud GPS, satelites y fix.</p>
          <p className="hint">Campos de calibracion BNO: SYS, GYR, ACC y MAG. Los actuadores se controlan por comandos, no por telemetria continua.</p>
        </Section>

        <Section title="Convencion de ejes">
          <p className="hint">Frente fisico = cara roja. Usa estos signos para alinear BNO055, dashboard y futuro control.</p>
          <div className="axis-live">
            <strong>Roll {Number(telemetry?.roll_deg ?? 0).toFixed(1)} deg</strong>
            <strong>Pitch {Number(telemetry?.pitch_deg ?? 0).toFixed(1)} deg</strong>
            <strong>Yaw {Number(telemetry?.yaw_deg ?? 0).toFixed(1)} deg</strong>
          </div>
          <div className="cal-steps">
            <CalStep done={false} title="1. Verificar roll" text="Inclina alrededor del eje de la cara roja. Debe cambiar roll; si gira al reves, invierte Roll signo." />
            <CalStep done={false} title="2. Verificar pitch" text="Levanta o baja la cara roja. Debe cambiar pitch; si responde al reves, invierte Pitch signo." />
            <CalStep done={false} title="3. Verificar yaw" text="Gira el CubeSat sobre la mesa. Debe cambiar yaw en el mismo sentido visual; si va al contrario, invierte Yaw signo." />
          </div>
          <SignField label="Roll signo" value={config.attitude.roll_sign} onChange={(v) => update("attitude.roll_sign", v)} />
          <Field label="Roll offset deg" type="number" value={config.attitude.roll_offset_deg} onChange={(v) => update("attitude.roll_offset_deg", Number(v))} />
          <SignField label="Pitch signo" value={config.attitude.pitch_sign} onChange={(v) => update("attitude.pitch_sign", v)} />
          <Field label="Pitch offset deg" type="number" value={config.attitude.pitch_offset_deg} onChange={(v) => update("attitude.pitch_offset_deg", Number(v))} />
          <SignField label="Yaw signo" value={config.attitude.yaw_sign} onChange={(v) => update("attitude.yaw_sign", v)} />
          <Field label="Yaw offset deg" type="number" value={config.attitude.yaw_offset_deg} onChange={(v) => update("attitude.yaw_offset_deg", Number(v))} />
        </Section>

        <Section title="Servo">
          <Field label="Inicial segura" type="number" value={config.servo.initial_safe_deg} onChange={(v) => update("servo.initial_safe_deg", Number(v))} />
          <Field label="Liberar paracaidas" type="number" value={config.servo.parachute_release_deg} onChange={(v) => update("servo.parachute_release_deg", Number(v))} />
          <Field label="Brazos abiertos" type="number" value={config.servo.arms_open_deg} onChange={(v) => update("servo.arms_open_deg", Number(v))} />
          <Field label="Brazos cerrados" type="number" value={config.servo.arms_closed_deg} onChange={(v) => update("servo.arms_closed_deg", Number(v))} />
          <Toggle label="Confirmacion requerida" checked={config.servo.confirmation_required} onChange={(v) => update("servo.confirmation_required", v)} />
          <p className="hint">Estos angulos se usan en la maquina de estados para liberar paracaidas y abrir brazos.</p>
          <button type="button" className="secondary-btn" disabled={commandBusy} onClick={() => void applyMissionConfig()}>
            <SlidersHorizontal size={15} /> Aplicar servo
          </button>
          <button type="button" className="primary-btn" disabled={commandBusy} onClick={() => void saveAndApplyMissionConfig()}>
            <Save size={15} /> Guardar y aplicar servo
          </button>
          <ControlRange label="Servo prueba" min={0} max={180} value={servoDeg} unit="deg" onChange={setServoDeg} />
          <button type="button" className="primary-btn" disabled={commandBusy} onClick={() => sendCommand("SET_SERVO_POSITION", { angle_deg: servoDeg })}>
            <SlidersHorizontal size={15} /> Mover servo
          </button>
        </Section>

        <Section title="Motores">
          <MotorLayoutDiagram />
          <p className="motor-line">La cara roja indica el frente fisico del CubeSat. Verifica que M1-M4 coincidan con esta planta antes de probar ESC.</p>
          <Toggle label="Modo mantenimiento" checked={config.maintenance_mode} onChange={(v) => update("maintenance_mode", v)} />
          <div className={config.maintenance_mode ? "esc-status armed" : "esc-status"}>
            {config.maintenance_mode ? "ESC habilitados para prueba" : "ESC bloqueados: activa y guarda modo mantenimiento"}
          </div>
          {!config.maintenance_mode && (
            <button type="button" className="primary-btn" disabled={commandBusy} onClick={() => void enableMaintenance()}>
              <Save size={15} /> Activar mantenimiento
            </button>
          )}
          <ControlRange label="Velocidad prueba" min={0} max={100} value={motorSpeedPct} unit="%" onChange={setMotorSpeedPct} />
          <div className="command-grid compact">
            {[1, 2, 3, 4].map((motor) => (
              <button
                type="button"
                className="command"
                disabled={commandBusy || !config.maintenance_mode}
                key={motor}
                onClick={() => sendCommand("MOTOR_TEST", { motor, speed_pct: motorSpeedPct, duration_ms: 700 }, "MOTOR")}
                title={config.maintenance_mode ? `Probar M${motor}` : "Activa modo mantenimiento"}
              >
                <Play size={15} />
                <span>M{motor}</span>
              </button>
            ))}
          </div>
          <button type="button" className="secondary-btn" disabled={commandBusy} onClick={() => sendCommand("MOTORS_STOP", {}, "DETENER")}>
            <Square size={15} /> Detener motores
          </button>
        </Section>

        <Section title="Control PID">
          <div className="command-grid">
            <button type="button" className="command" disabled={commandBusy} onClick={() => sendCommand("CONTROL_ON", {}, "CONTROL")}>
              <Play size={15} />
              <span>Control ON</span>
            </button>
            <button type="button" className="command" disabled={commandBusy} onClick={() => sendCommand("CONTROL_OFF", {}, "DETENER")}>
              <Square size={15} />
              <span>Control OFF</span>
            </button>
          </div>
          <PidFields axis="Roll" basePath="control.roll" config={config} update={update} />
          <button type="button" className="secondary-btn" disabled={commandBusy} onClick={() => void applyPidAxis("ROLL")}>
            <SlidersHorizontal size={15} /> Aplicar PID Roll
          </button>
          <PidFields axis="Pitch" basePath="control.pitch" config={config} update={update} />
          <button type="button" className="secondary-btn" disabled={commandBusy} onClick={() => void applyPidAxis("PITCH")}>
            <SlidersHorizontal size={15} /> Aplicar PID Pitch
          </button>
          <PidFields axis="Yaw" basePath="control.yaw" config={config} update={update} />
          <button type="button" className="secondary-btn" disabled={commandBusy} onClick={() => void applyPidAxis("YAW")}>
            <SlidersHorizontal size={15} /> Aplicar PID Yaw
          </button>
        </Section>

        <Section title="Descenso asistido">
          <Field label="Objetivo m/s" type="number" value={config.control.target_descent_mps} onChange={(v) => update("control.target_descent_mps", Number(v))} />
          <Field label="Kd descenso us/(m/s)" type="number" value={config.control.descent_kd_us_per_mps} onChange={(v) => update("control.descent_kd_us_per_mps", Number(v))} />
          <Field label="Assist max us" type="number" value={config.control.max_descent_assist_us} onChange={(v) => update("control.max_descent_assist_us", Number(v))} />
          <button type="button" className="primary-btn" disabled={commandBusy} onClick={() => void applyDescentConfig()}>
            <Save size={15} /> Aplicar descenso
          </button>
        </Section>

        <Section title="Base y trims motores">
          <Field label="Base PWM us" type="number" value={config.control.base_descent_us} onChange={(v) => update("control.base_descent_us", Number(v))} />
          <Field label="PWM max motor" type="number" value={config.control.motor_max_us} onChange={(v) => update("control.motor_max_us", Number(v))} />
          <Field label="M1 trim us" type="number" value={config.control.m1_trim_us} onChange={(v) => update("control.m1_trim_us", Number(v))} />
          <Field label="M2 trim us" type="number" value={config.control.m2_trim_us} onChange={(v) => update("control.m2_trim_us", Number(v))} />
          <Field label="M3 trim us" type="number" value={config.control.m3_trim_us} onChange={(v) => update("control.m3_trim_us", Number(v))} />
          <Field label="M4 trim us" type="number" value={config.control.m4_trim_us} onChange={(v) => update("control.m4_trim_us", Number(v))} />
          <p className="hint">Valores actuales del control probado: base 1240 us, max 1700 us, trims M1 -100, M2 +100, M3 -100, M4 +100 us.</p>
          <button type="button" className="secondary-btn" disabled={commandBusy} onClick={() => void applyDescentConfig()}>
            <SlidersHorizontal size={15} /> Aplicar base
          </button>
          <button type="button" className="secondary-btn" disabled={commandBusy} onClick={() => void applyTrimConfig()}>
            <SlidersHorizontal size={15} /> Aplicar trims
          </button>
          <button type="button" className="primary-btn" disabled={commandBusy} onClick={() => void saveAndApplyDescentConfig()}>
            <Save size={15} /> Guardar y aplicar base
          </button>
          <button type="button" className="primary-btn" disabled={commandBusy} onClick={() => void saveAndApplyTrimConfig()}>
            <Save size={15} /> Guardar y aplicar trims
          </button>
        </Section>

        <Section title="Deteccion vuelo">
          <Field label="Freefall g" type="number" value={config.mission_detection.freefall_accel_threshold_g} onChange={(v) => update("mission_detection.freefall_accel_threshold_g", Number(v))} />
          <Field label="Timeout paracaidas ms" type="number" value={config.mission_detection.parachute_verify_timeout_ms} onChange={(v) => update("mission_detection.parachute_verify_timeout_ms", Number(v))} />
          <Field label="Alt aterrizaje m" type="number" value={config.mission_detection.landing_altitude_m} onChange={(v) => update("mission_detection.landing_altitude_m", Number(v))} />
          <Field label="Vel aterrizaje m/s" type="number" value={config.mission_detection.landing_speed_mps} onChange={(v) => update("mission_detection.landing_speed_mps", Number(v))} />
          <button type="button" className="primary-btn" disabled={commandBusy} onClick={() => void applyMissionConfig()}>
            <Save size={15} /> Aplicar mision
          </button>
        </Section>

        <Section title="BNO055">
          <div className="cal-grid">
            <CalBadge label="SYS" value={bno.sys} />
            <CalBadge label="GYR" value={bno.gyro} />
            <CalBadge label="ACC" value={bno.accel} />
            <CalBadge label="MAG" value={bno.mag} />
          </div>
          <div className="cal-steps">
            <CalStep done={bno.gyro >= 3} title="1. Giroscopio" text="Deja el CubeSat quieto sobre la mesa hasta que GYR llegue a 3." />
            <CalStep done={bno.accel >= 3} title="2. Acelerometro" text="Coloca el CubeSat en sus 6 caras, pausando 2 segundos por cara." />
            <CalStep done={bno.mag >= 3} title="3. Magnetometro" text="Haz movimientos suaves en forma de ocho, lejos de metal, cables de potencia e imanes." />
            <CalStep done={bno.sys >= 3} title="4. Sistema" text="Cuando SYS llegue a 3, la fusion del BNO055 esta lista para guardar offsets." />
          </div>
          <button type="button" className="primary-btn" disabled={commandBusy} onClick={() => sendCommand("BNO_CALIBRATE")}>
            <Crosshair size={15} /> Iniciar calibracion
          </button>
          <button type="button" className="secondary-btn" disabled={!bnoReady || commandBusy} onClick={() => sendCommand("BNO_SAVE_OFFSETS")}>
            <Save size={15} /> Guardar offsets
          </button>
          <button type="button" className="secondary-btn" disabled={commandBusy} onClick={() => sendCommand("BNO_RESET_CALIBRATION")}>
            <RotateCcw size={15} /> Reiniciar BNO
          </button>
        </Section>

        <Section title="Bateria">
          <Field label="Celdas" type="number" value={config.battery.cells} onChange={(v) => update("battery.cells", Number(v))} />
          <Field label="Voltaje max" type="number" value={config.battery.max_voltage_v} onChange={(v) => update("battery.max_voltage_v", Number(v))} />
          <Field label="Warning" type="number" value={config.battery.warning_voltage_v} onChange={(v) => update("battery.warning_voltage_v", Number(v))} />
          <Field label="Critical" type="number" value={config.battery.critical_voltage_v} onChange={(v) => update("battery.critical_voltage_v", Number(v))} />
          <Field label="Factor divisor" type="number" value={config.battery.divider_factor} onChange={(v) => update("battery.divider_factor", Number(v))} />
        </Section>

        <Section title="Seguridad">
          <Toggle label="Doble confirmacion" checked={config.require_double_confirm} onChange={(v) => update("require_double_confirm", v)} />
          <Field label="Transporte comandos" value={config.command_transport} onChange={(v) => update("command_transport", v)} />
          <p className="hint">Comandos criticos: ARMAR, DESARMAR, LIBERAR, ABRIR, CERRAR, CORTAR, ABORTAR, MOTOR y DETENER.</p>
        </Section>

        <Section title="Simulacion">
          <Field label="Frecuencia Hz" type="number" value={config.simulator.frequency_hz} onChange={(v) => update("simulator.frequency_hz", Number(v))} />
          <Field label="Altitud maxima" type="number" value={config.simulator.max_altitude_m} onChange={(v) => update("simulator.max_altitude_m", Number(v))} />
          <Toggle label="Publicar RF" checked={config.simulator.publish_rf} onChange={(v) => update("simulator.publish_rf", v)} />
          <Toggle label="Publicar MQTT" checked={config.simulator.publish_mqtt} onChange={(v) => update("simulator.publish_mqtt", v)} />
        </Section>
      </div>
    </main>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="settings-section">
      <h2>{title}</h2>
      {children}
    </section>
  );
}

function Field({ label, value, onChange, type = "text" }: { label: string; value: string | number; onChange: (v: string) => void; type?: string }) {
  return (
    <label className="field">
      <span>{label}</span>
      <input type={type} value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="toggle">
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
      <span>{label}</span>
    </label>
  );
}

function CalBadge({ label, value }: { label: string; value: number }) {
  return (
    <div className={value >= 3 ? "cal-badge ok" : "cal-badge"}>
      <span>{label}</span>
      <strong>{value}/3</strong>
    </div>
  );
}

function CalStep({ done, title, text }: { done: boolean; title: string; text: string }) {
  return (
    <div className={done ? "cal-step done" : "cal-step"}>
      <strong>{title}</strong>
      <span>{text}</span>
    </div>
  );
}

function SignField({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <label className="field">
      <span>{label}</span>
      <select value={value} onChange={(event) => onChange(Number(event.target.value))}>
        <option value={1}>Normal (+1)</option>
        <option value={-1}>Invertido (-1)</option>
      </select>
    </label>
  );
}

function PidFields({ axis, basePath, config, update }: { axis: string; basePath: string; config: any; update: (path: string, value: unknown) => void }) {
  const pid = basePath.split(".").reduce((cursor, part) => cursor[part], config);
  return (
    <div className="pid-block">
      <p className="hint">{axis}</p>
      <Field label={`${axis} KP`} type="number" value={pid.kp} onChange={(v) => update(`${basePath}.kp`, Number(v))} />
      <Field label={`${axis} KI`} type="number" value={pid.ki} onChange={(v) => update(`${basePath}.ki`, Number(v))} />
      <Field label={`${axis} KD`} type="number" value={pid.kd} onChange={(v) => update(`${basePath}.kd`, Number(v))} />
    </div>
  );
}

function ControlRange({
  label,
  min,
  max,
  value,
  unit,
  onChange
}: {
  label: string;
  min: number;
  max: number;
  value: number;
  unit: string;
  onChange: (value: number) => void;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      <input type="range" min={min} max={max} value={value} onChange={(event) => onChange(Number(event.target.value))} />
      <strong>{value} {unit}</strong>
    </label>
  );
}

const defaultConfig = {
  station_name: "MISTISAT Base Local",
  mission_id: "MISTISAT-SIM-001",
  vehicle_id: 1,
  refresh_hz: 10,
  command_transport: "AUTO",
  maintenance_mode: false,
  require_double_confirm: true,
  serial: { enabled: false, port: "COM3", baudrate: 57600, timeout_s: 2 },
  mqtt: { enabled: false, host: "localhost", port: 1883, topic_base: "mistisat/{vehicle_id}", tls: false },
  servo: { initial_safe_deg: 180, parachute_release_deg: 150, arms_open_deg: 0, arms_closed_deg: 180, confirmation_required: true },
  battery: { cells: 2, max_voltage_v: 8.4, warning_voltage_v: 7.0, critical_voltage_v: 6.6, divider_factor: 4 },
  attitude: { roll_sign: 1, pitch_sign: 1, yaw_sign: -1, roll_offset_deg: 0, pitch_offset_deg: 0, yaw_offset_deg: 0 },
  simulator: { enabled: true, frequency_hz: 5, max_altitude_m: 104, publish_rf: true, publish_mqtt: true },
  control: {
    roll: { kp: 10, ki: 0, kd: 0 },
    pitch: { kp: 10, ki: 0, kd: 0 },
    yaw: { kp: 5, ki: 0, kd: 0 },
    target_descent_mps: -1.5,
    base_descent_us: 1240,
    descent_kd_us_per_mps: 140,
    max_descent_assist_us: 400,
    motor_max_us: 1700,
    m1_trim_us: -100,
    m2_trim_us: 100,
    m3_trim_us: -100,
    m4_trim_us: 100
  },
  mission_detection: {
    freefall_accel_threshold_g: 0.45,
    parachute_verify_timeout_ms: 3000,
    landing_altitude_m: 1.0,
    landing_speed_mps: 0.45
  }
};
