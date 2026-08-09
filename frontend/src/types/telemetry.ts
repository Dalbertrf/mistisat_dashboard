export type FlightState =
  | "BOOT"
  | "SELF_TEST"
  | "SAFE"
  | "ARMED"
  | "ASCENT"
  | "FREE_FALL"
  | "PARACHUTE_DEPLOY"
  | "PARACHUTE_DESCENT"
  | "ARMS_DEPLOY"
  | "CONTROLLED_DESCENT"
  | "LANDED"
  | "FAILSAFE"
  | "ABORT";

export interface TelemetrySample {
  vehicle_id: number;
  boot_id: number;
  sequence: number;
  time_boot_ms: number;
  mission_id: string;
  received_via_rf: boolean;
  received_via_mqtt: boolean;
  rf_latency_ms: number | null;
  mqtt_latency_ms: number | null;
  flight_state: FlightState;
  previous_state: FlightState | null;
  armed: boolean;
  health_flags: number;
  failsafe_flags: number;
  roll_deg: number;
  pitch_deg: number;
  yaw_deg: number;
  bno_sys_cal: number;
  bno_gyro_cal: number;
  bno_accel_cal: number;
  bno_mag_cal: number;
  bno_valid: boolean;
  heading_reliable: boolean;
  latitude_deg: number;
  longitude_deg: number;
  gps_altitude_m: number;
  ground_speed_mps: number;
  course_deg: number;
  satellites: number;
  hdop: number;
  fix_type: string;
  gps_valid: boolean;
  pressure_pa: number;
  ground_pressure_pa: number;
  baro_reference_valid: boolean;
  bmp_temperature_c: number;
  internal_temperature_c: number;
  baro_altitude_relative_m: number;
  gps_relative_altitude_m: number;
  baro_gps_delta_m: number;
  estimated_altitude_m: number;
  vertical_speed_mps: number;
  battery_voltage_v: number;
  battery_min_voltage_v: number;
  battery_percent: number;
  battery_low: boolean;
  servo_angle_deg: number;
  servo_target_deg: number;
  parachute_state: string;
  arms_state: string;
  cutter_state: string;
  motors_armed: boolean;
  motor1_us: number;
  motor2_us: number;
  motor3_us: number;
  motor4_us: number;
  temperature_c: number;
  humidity_pct: number;
  eco2_ppm: number;
  tvoc_ppb: number;
  aqi: number;
  ens_status: string;
  free_storage_mb: number;
  gsm_connected: boolean;
  gsm_rssi: number;
  mqtt_connected: boolean;
  pending_images: number;
  last_image_id: string | null;
  rf_online: boolean;
  packet_rate_hz: number;
  drop_count: number;
  rf_rssi: number | null;
}

export interface EventRecord {
  id: string;
  timestamp: string;
  severity: "DEBUG" | "INFO" | "WARNING" | "CRITICAL";
  source: string;
  type: string;
  description: string;
}

export interface ImageRecord {
  image_id: string;
  capture_sequence: number;
  capture_utc: string;
  latitude: number;
  longitude: number;
  altitude: number;
  mining_detected: boolean;
  mining_score: number;
  vegetation_pct: number;
  exposed_soil_pct: number;
  thumbnail_url: string;
  preview_url: string;
  upload_status: string;
}

export interface LinkStatus {
  rf: { online: boolean; latency_ms: number; packets: number; loss: number };
  mqtt: { online: boolean; latency_ms: number; packets: number; loss: number };
  gsm: { online: boolean; rssi: number; operator: string };
}

export type WsMessage =
  | { type: "telemetry_update"; payload: TelemetrySample }
  | { type: "event"; payload: EventRecord }
  | { type: "image_update"; payload: ImageRecord }
  | { type: "link_update"; payload: LinkStatus };
