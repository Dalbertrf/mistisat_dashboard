from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


FlightState = Literal[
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
    "ABORT",
]


class TelemetrySample(BaseModel):
    vehicle_id: int = 1
    boot_id: int = 8372
    sequence: int
    time_boot_ms: int
    gps_utc: datetime | None = None
    mission_id: str = "MISTISAT-SIM-001"
    rf_rx_timestamp: datetime | None = None
    mqtt_rx_timestamp: datetime | None = None
    base_rx_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    received_via_rf: bool = False
    received_via_mqtt: bool = False
    rf_latency_ms: int | None = None
    mqtt_latency_ms: int | None = None
    flight_state: FlightState = "BOOT"
    previous_state: FlightState | None = None
    state_time_ms: int = 0
    armed: bool = False
    failsafe_flags: int = 0
    health_flags: int = 0
    roll_deg: float = 0
    pitch_deg: float = 0
    yaw_deg: float = 0
    roll_rate_rad_s: float = 0
    pitch_rate_rad_s: float = 0
    yaw_rate_rad_s: float = 0
    accel_x_mps2: float = 0
    accel_y_mps2: float = 0
    accel_z_mps2: float = 9.81
    latitude_deg: float = -16.398451
    longitude_deg: float = -71.535112
    gps_altitude_m: float = 0
    ground_speed_mps: float = 0
    course_deg: float = 0
    satellites: int = 0
    hdop: float = 99.9
    fix_type: str = "NO_FIX"
    gps_valid: bool = False
    pressure_pa: float = 101240
    ground_pressure_pa: float = 101325
    baro_reference_valid: bool = False
    bmp_temperature_c: float = 22
    internal_temperature_c: float = 22
    baro_altitude_relative_m: float = 0
    gps_relative_altitude_m: float = 0
    baro_gps_delta_m: float = 0
    estimated_altitude_m: float = 0
    vertical_speed_mps: float = 0
    vertical_acceleration_mps2: float | None = None
    bno_sys_cal: int = 0
    bno_gyro_cal: int = 0
    bno_accel_cal: int = 0
    bno_mag_cal: int = 0
    bno_valid: bool = False
    heading_reliable: bool = False
    battery_voltage_v: float = 8.1
    battery_min_voltage_v: float = 8.1
    battery_percent: int = 92
    battery_low: bool = False
    adc_raw: int | None = None
    servo_angle_deg: int = 180
    servo_target_deg: int = 180
    parachute_state: str = "INITIAL_SAFE"
    arms_state: str = "CLOSED"
    cutter_state: str = "SAFE"
    motors_armed: bool = False
    motor1_us: int = 1000
    motor2_us: int = 1000
    motor3_us: int = 1000
    motor4_us: int = 1000
    temperature_c: float = 24.6
    humidity_pct: float = 42.0
    eco2_ppm: int = 430
    tvoc_ppb: int = 14
    aqi: int = 1
    ens_status: str = "NORMAL"
    environment_valid: bool = False
    environment_age_ms: int = 0
    rpi_online: bool = False
    camera_ok: bool = False
    storage_ok: bool = False
    free_storage_mb: int = 29400
    cpu_temperature_c: float = 49.0
    cpu_usage_pct: float = 28.0
    gsm_connected: bool = False
    gsm_rssi: int = -67
    mqtt_connected: bool = False
    pending_images: int = 7
    last_image_id: str | None = None
    rf_online: bool = False
    packet_rate_hz: float = 0
    drop_count: int = 0
    last_packet_age_ms: int = 0
    rf_rssi: int | None = None
    sources: list[str] = Field(default_factory=list)


class EventRecord(BaseModel):
    id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    severity: Literal["DEBUG", "INFO", "WARNING", "CRITICAL"] = "INFO"
    source: str = "SIM"
    type: str
    description: str


class ImageRecord(BaseModel):
    image_id: str
    capture_sequence: int
    capture_utc: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    latitude: float
    longitude: float
    altitude: float
    roll: float
    pitch: float
    yaw: float
    mining_detected: bool = False
    mining_score: float = 0
    vegetation_pct: float = 0
    exposed_soil_pct: float = 0
    thumbnail_url: str
    preview_url: str
    upload_status: str = "UPLOADED"
    file_size: int = 0
    width: int = 1280
    height: int = 720
