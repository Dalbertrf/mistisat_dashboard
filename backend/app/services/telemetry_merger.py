from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from app.schemas.telemetry import TelemetrySample


Source = Literal["RF", "MQTT", "SIM"]


class TelemetryMerger:
    def __init__(self) -> None:
        self._samples: dict[tuple[int, int, int], TelemetrySample] = {}
        self.latest: TelemetrySample | None = None

    def ingest(self, sample: TelemetrySample, source: Source) -> TelemetrySample:
        now = datetime.now(timezone.utc)
        key = (sample.vehicle_id, sample.boot_id, sample.sequence)
        existing = self._samples.get(key)
        if existing is None:
            if self.latest is not None:
                existing = self.latest.model_copy(deep=True)
                existing.vehicle_id = sample.vehicle_id
                existing.boot_id = sample.boot_id
                existing.sequence = sample.sequence
                existing.time_boot_ms = sample.time_boot_ms
                existing.gps_utc = sample.gps_utc
                existing.rf_rx_timestamp = None
                existing.mqtt_rx_timestamp = None
                existing.received_via_rf = False
                existing.received_via_mqtt = False
                existing.sources = []
            else:
                existing = sample
            existing.base_rx_timestamp = now
            self._samples[key] = existing

        data = sample.model_dump()
        defaults = TelemetrySample(sequence=sample.sequence, time_boot_ms=sample.time_boot_ms).model_dump()
        esp_preferred_fields = {
            "flight_state",
            "previous_state",
            "state_time_ms",
            "armed",
            "failsafe_flags",
            "health_flags",
            "roll_deg",
            "pitch_deg",
            "yaw_deg",
            "roll_rate_rad_s",
            "pitch_rate_rad_s",
            "yaw_rate_rad_s",
            "accel_x_mps2",
            "accel_y_mps2",
            "accel_z_mps2",
            "latitude_deg",
            "longitude_deg",
            "gps_altitude_m",
            "ground_speed_mps",
            "course_deg",
            "satellites",
            "hdop",
            "fix_type",
            "gps_valid",
            "pressure_pa",
            "ground_pressure_pa",
            "baro_reference_valid",
            "baro_altitude_relative_m",
            "gps_relative_altitude_m",
            "baro_gps_delta_m",
            "estimated_altitude_m",
            "vertical_speed_mps",
            "battery_voltage_v",
            "battery_percent",
            "servo_angle_deg",
            "parachute_state",
            "arms_state",
            "cutter_state",
            "motors_armed",
            "motor1_us",
            "motor2_us",
            "motor3_us",
            "motor4_us",
        }
        always_merge_fields = {
            "vehicle_id",
            "boot_id",
            "sequence",
            "time_boot_ms",
            "mission_id",
            "gps_utc",
            "rf_rx_timestamp",
            "mqtt_rx_timestamp",
            "base_rx_timestamp",
            "rf_latency_ms",
            "mqtt_latency_ms",
            "rf_online",
            "packet_rate_hz",
            "drop_count",
            "last_packet_age_ms",
            "rf_rssi",
            "sources",
            "armed",
            "failsafe_flags",
            "health_flags",
            "servo_angle_deg",
            "servo_target_deg",
            "parachute_state",
            "arms_state",
            "cutter_state",
            "motors_armed",
            "motor1_us",
            "motor2_us",
            "motor3_us",
            "motor4_us",
        }
        rf_link_fields = {
            "rf_rx_timestamp",
            "rf_latency_ms",
            "rf_online",
            "packet_rate_hz",
            "drop_count",
            "last_packet_age_ms",
            "rf_rssi",
        }
        mqtt_link_fields = {
            "mqtt_rx_timestamp",
            "mqtt_latency_ms",
            "mqtt_connected",
        }
        for field, value in data.items():
            if value is not None and field not in {"sources", "received_via_rf", "received_via_mqtt"}:
                if source == "MQTT" and field in rf_link_fields:
                    continue
                if source == "RF" and field in mqtt_link_fields:
                    continue
                if field not in always_merge_fields and value == defaults.get(field):
                    continue
                if source == "MQTT" and field in esp_preferred_fields and value == defaults.get(field):
                    continue
                setattr(existing, field, value)

        measured_latency = int((now - sample.gps_utc).total_seconds() * 1000) if sample.gps_utc else None
        if source in {"RF", "SIM"}:
            existing.received_via_rf = True
            existing.rf_rx_timestamp = existing.rf_rx_timestamp or now
            existing.rf_latency_ms = 35 if source == "SIM" else measured_latency
        if source in {"MQTT", "SIM"}:
            existing.received_via_mqtt = True
            existing.mqtt_rx_timestamp = existing.mqtt_rx_timestamp or now
            existing.mqtt_latency_ms = 245 if source == "SIM" else measured_latency
        if source not in existing.sources:
            existing.sources.append(source)

        self.latest = existing
        if len(self._samples) > 3000:
            oldest = sorted(self._samples.keys(), key=lambda item: item[2])[:500]
            for old_key in oldest:
                self._samples.pop(old_key, None)
        return existing

    def history(self, limit: int = 300) -> list[TelemetrySample]:
        return sorted(self._samples.values(), key=lambda item: item.sequence)[-limit:]
