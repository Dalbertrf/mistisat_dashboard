from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


PROJECT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_DIR / "backend"
CONFIG_PATH = PROJECT_DIR / "config" / "station_config.json"
DATA_DIR = PROJECT_DIR / "data"
MISSIONS_DIR = PROJECT_DIR / "missions"


class SerialConfig(BaseModel):
    enabled: bool = False
    port: str = "COM3"
    baudrate: int = 57600
    reconnect: bool = True
    timeout_s: float = 2.0


class MqttConfig(BaseModel):
    enabled: bool = False
    host: str = "localhost"
    port: int = 1883
    username: str | None = None
    password: str | None = None
    password_env: str = "MISTISAT_MQTT_PASSWORD"
    tls: bool = False
    client_id: str = "mistisat-ground-station"
    keepalive_s: int = 30
    qos: int = 0
    retain: bool = False
    topic_base: str = "mistisat"


class ServoConfig(BaseModel):
    initial_safe_deg: int = 180
    parachute_release_deg: int = 150
    arms_open_deg: int = 0
    arms_closed_deg: int = 180
    min_deg: int = 0
    max_deg: int = 180
    move_speed_deg_s: int = 90
    timeout_ms: int = 5000
    confirmation_required: bool = True


class BatteryConfig(BaseModel):
    cells: int = 2
    max_voltage_v: float = 8.4
    nominal_voltage_v: float = 7.4
    warning_voltage_v: float = 7.0
    critical_voltage_v: float = 6.6
    r1_kohm: float = 30
    r2_kohm: float = 10
    divider_factor: float = 4


class AttitudeConfig(BaseModel):
    roll_sign: int = 1
    pitch_sign: int = 1
    yaw_sign: int = -1
    roll_offset_deg: float = 0
    pitch_offset_deg: float = 0
    yaw_offset_deg: float = 0


class SimulatorConfig(BaseModel):
    enabled: bool = True
    publish_rf: bool = True
    publish_mqtt: bool = True
    frequency_hz: int = 5
    max_altitude_m: float = 104.0
    route_radius_m: float = 420.0


class AxisPidConfig(BaseModel):
    kp: float = 10.0
    ki: float = 0.0
    kd: float = 0.0


class ControlConfig(BaseModel):
    roll: AxisPidConfig = Field(default_factory=AxisPidConfig)
    pitch: AxisPidConfig = Field(default_factory=AxisPidConfig)
    yaw: AxisPidConfig = Field(default_factory=lambda: AxisPidConfig(kp=5.0, ki=0.0, kd=0.0))
    target_descent_mps: float = -1.5
    base_descent_us: int = 1240
    descent_kd_us_per_mps: int = 140
    max_descent_assist_us: int = 400
    motor_max_us: int = 1700
    m1_trim_us: int = -100
    m2_trim_us: int = 100
    m3_trim_us: int = -100
    m4_trim_us: int = 100


class MissionDetectionConfig(BaseModel):
    freefall_accel_threshold_g: float = 0.45
    parachute_verify_timeout_ms: int = 3000
    landing_altitude_m: float = 1.0
    landing_speed_mps: float = 0.45


class StationConfig(BaseModel):
    station_name: str = "MISTISAT Base Local"
    mission_id: str = "MISTISAT-SIM-001"
    vehicle_id: int = 1
    theme: str = "dark"
    units: str = "metric"
    refresh_hz: int = 10
    command_transport: str = "AUTO"
    maintenance_mode: bool = False
    require_double_confirm: bool = True
    serial: SerialConfig = Field(default_factory=SerialConfig)
    mqtt: MqttConfig = Field(default_factory=MqttConfig)
    servo: ServoConfig = Field(default_factory=ServoConfig)
    battery: BatteryConfig = Field(default_factory=BatteryConfig)
    attitude: AttitudeConfig = Field(default_factory=AttitudeConfig)
    simulator: SimulatorConfig = Field(default_factory=SimulatorConfig)
    control: ControlConfig = Field(default_factory=ControlConfig)
    mission_detection: MissionDetectionConfig = Field(default_factory=MissionDetectionConfig)


def load_config() -> StationConfig:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not CONFIG_PATH.exists():
        cfg = StationConfig()
        save_config(cfg)
        return cfg
    raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    raw.setdefault("mqtt", {})["username"] = os.getenv("MISTISAT_MQTT_USER", raw.get("mqtt", {}).get("username"))
    return StationConfig.model_validate(raw)


def save_config(config: StationConfig | dict[str, Any]) -> StationConfig:
    cfg = config if isinstance(config, StationConfig) else StationConfig.model_validate(config)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(cfg.model_dump_json(indent=2), encoding="utf-8")
    return cfg
