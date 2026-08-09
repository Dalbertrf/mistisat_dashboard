from __future__ import annotations

import asyncio
import json
import math
import threading
import time
from datetime import datetime, timezone

from pymavlink.dialects.v20 import common as mavlink2
from serial import Serial

from app.config import StationConfig
from app.schemas.telemetry import TelemetrySample
from app.services.mission_logger import MissionLogger
from app.services.telemetry_merger import TelemetryMerger
from app.websocket.manager import WebSocketManager


class SerialMavlinkReceiver:
    """Hybrid JSON/MAVLink reader for the MISTISAT RF link on COM8.

    New firmware sends one JSON object per telemetry sample. Older vehicle code
    still emits MAVLink v2; decoding both formats keeps the station useful while
    the RF/ESP32 firmware is being changed in the field.
    """

    def __init__(
        self,
        config: StationConfig,
        merger: TelemetryMerger,
        ws: WebSocketManager,
        logger: MissionLogger,
    ) -> None:
        self.config = config
        self.merger = merger
        self.ws = ws
        self.logger = logger
        self.connected = False
        self._running = False
        self._task: asyncio.Task | None = None
        self._serial: Serial | None = None
        self._serial_write_lock = threading.Lock()
        self._packet_count = 0
        self._drop_count = 0
        self._last_packet_monotonic = 0.0
        self._started_monotonic = time.monotonic()
        self._latest_rf_sample: TelemetrySample | None = None
        self._mavlink = mavlink2.MAVLink(None)
        self._mav_sample = TelemetrySample(sequence=0, time_boot_ms=0)
        self._json_buffer: bytearray | None = None
        self._json_brace_depth = 0
        self._last_broadcast_monotonic = 0.0
        self._last_link_broadcast_monotonic = 0.0
        self._broadcast_tasks: set[asyncio.Task] = set()
        self._pending_telemetry_broadcast: dict | None = None
        self._telemetry_broadcast_task: asyncio.Task | None = None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._running = True
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            await asyncio.wait([self._task], timeout=1)
        if self._serial and self._serial.is_open:
            self._serial.close()

    async def _loop(self) -> None:
        while self._running:
            try:
                await self._connect()
                while self._running and self._serial:
                    raw_chunk = await asyncio.to_thread(self._serial.read, 256)
                    if not raw_chunk:
                        await self._publish_link_status()
                        continue
                    await self._handle_chunk(raw_chunk)
            except Exception as exc:
                if self.connected:
                    event = self.logger.log("RF_DISCONNECTED", f"RF desconectado: {exc}", "WARNING", "RF")
                    await self.ws.broadcast({"type": "event", "payload": event.model_dump(mode="json")})
                self.connected = False
                if self._serial and self._serial.is_open:
                    self._serial.close()
                self._serial = None
                await self._publish_link_status()
                if not self.config.serial.reconnect:
                    return
                await asyncio.sleep(1.5)

    async def _connect(self) -> None:
        self._serial = Serial(self.config.serial.port, self.config.serial.baudrate, timeout=0.2)
        self._serial.reset_input_buffer()
        self.connected = True
        self._started_monotonic = time.monotonic()
        event = self.logger.log(
            "RF_CONNECTED",
            f"RF JSON/MAVLink conectado en {self.config.serial.port} @ {self.config.serial.baudrate}",
            "INFO",
            "RF",
        )
        await self.ws.broadcast({"type": "event", "payload": event.model_dump(mode="json")})
        await self._publish_link_status(force=True)

    def send_command(self, payload: dict) -> bool:
        if not self._serial or not self._serial.is_open:
            return False
        line = json.dumps(payload, separators=(",", ":")) + "\n"
        with self._serial_write_lock:
            self._serial.write(line.encode("utf-8"))
            self._serial.flush()
        return True

    async def _handle_chunk(self, raw_chunk: bytes) -> None:
        for byte in raw_chunk:
            if self._json_buffer is not None:
                self._json_buffer.append(byte)
                if byte == ord("{"):
                    self._json_brace_depth += 1
                elif byte == ord("}"):
                    self._json_brace_depth -= 1
                if self._json_brace_depth <= 0:
                    await self._handle_json_line(bytes(self._json_buffer))
                    self._json_buffer = None
                    self._json_brace_depth = 0
                elif len(self._json_buffer) > 4096:
                    self._json_buffer = None
                    self._json_brace_depth = 0
                    self._drop_count += 1
                continue

            if byte == ord("{"):
                self._json_buffer = bytearray([byte])
                self._json_brace_depth = 1
                continue

            try:
                msg = self._mavlink.parse_char(bytes([byte]))
            except Exception:
                self._drop_count += 1
                continue
            if msg:
                await self._handle_mavlink_message(msg)

    async def _handle_json_line(self, raw_line: bytes) -> None:
        try:
            line = raw_line.decode("utf-8", errors="ignore").strip()
            if not line or not line.startswith("{"):
                return
            payload = json.loads(line)
            payload = self._expand_json_payload(payload)
            sample = TelemetrySample.model_validate(payload)
        except Exception:
            self._drop_count += 1
            return

        self._packet_count += 1
        self._last_packet_monotonic = time.monotonic()
        sample.rf_online = True
        sample.received_via_rf = True
        sample.packet_rate_hz = self.packet_rate_hz
        sample.drop_count = self._drop_count
        sample.last_packet_age_ms = 0
        sample.rf_rx_timestamp = datetime.now(timezone.utc)
        merged = self.merger.ingest(sample, "RF")
        self._latest_rf_sample = merged
        self._queue_telemetry_broadcast(merged)
        await self._publish_link_status()

    def _expand_json_payload(self, payload: dict) -> dict:
        aliases = {
            "v": "vehicle_id",
            "b": "boot_id",
            "q": "sequence",
            "t": "time_boot_ms",
            "r": "roll_deg",
            "p": "pitch_deg",
            "y": "yaw_deg",
            "rr": "roll_rate_rad_s",
            "pr": "pitch_rate_rad_s",
            "yr": "yaw_rate_rad_s",
            "ax": "accel_x_mps2",
            "ay": "accel_y_mps2",
            "az": "accel_z_mps2",
            "bn": "bno_valid",
            "cs": "bno_sys_cal",
            "cg": "bno_gyro_cal",
            "ca": "bno_accel_cal",
            "cm": "bno_mag_cal",
            "hr": "heading_reliable",
            "gv": "gps_valid",
            "fix": "fix_type",
            "lat": "latitude_deg",
            "lon": "longitude_deg",
            "ga": "gps_altitude_m",
            "gs": "ground_speed_mps",
            "crs": "course_deg",
            "sat": "satellites",
            "hd": "hdop",
            "pa": "pressure_pa",
            "gp": "ground_pressure_pa",
            "br": "baro_reference_valid",
            "bt": "bmp_temperature_c",
            "it": "internal_temperature_c",
            "ba": "baro_altitude_relative_m",
            "gr": "gps_relative_altitude_m",
            "bd": "baro_gps_delta_m",
            "ea": "estimated_altitude_m",
            "vs": "vertical_speed_mps",
            "bv": "battery_voltage_v",
            "bm": "battery_min_voltage_v",
            "bp": "battery_percent",
            "bl": "battery_low",
            "sv": "servo_angle_deg",
            "st": "servo_target_deg",
            "m1": "motor1_us",
            "m2": "motor2_us",
            "m3": "motor3_us",
            "m4": "motor4_us",
            "fs": "flight_state",
            "ps": "previous_state",
            "stm": "state_time_ms",
            "arm": "armed",
            "ff": "failsafe_flags",
            "hf": "health_flags",
            "pch": "parachute_state",
            "ars": "arms_state",
            "ct": "cutter_state",
            "ma": "motors_armed",
            "ev": "environment_valid",
            "tc": "temperature_c",
            "hu": "humidity_pct",
            "co2": "eco2_ppm",
            "tv": "tvoc_ppb",
            "aq": "aqi",
            "ens": "ens_status",
            "cam": "camera_ok",
            "rpi": "rpi_online",
            "mqtt": "mqtt_connected",
        }
        expanded = dict(payload)
        for short_name, long_name in aliases.items():
            if short_name in payload and long_name not in expanded:
                expanded[long_name] = payload[short_name]
        if "bmp_temperature_c" in expanded and "internal_temperature_c" not in expanded:
            expanded["internal_temperature_c"] = expanded["bmp_temperature_c"]
        expanded.setdefault("parachute_state", "INITIAL_SAFE")
        expanded.setdefault("arms_state", "CLOSED")
        expanded.setdefault("cutter_state", "SAFE")
        expanded.setdefault("motors_armed", False)
        if "fix_type" in expanded and "gps_valid" not in expanded:
            expanded["gps_valid"] = expanded["fix_type"] not in {"NO_FIX", "NO_GPS", ""}
        if all(key in expanded for key in ("bno_sys_cal", "bno_gyro_cal", "bno_accel_cal", "bno_mag_cal")):
            expanded.setdefault(
                "bno_valid",
                min(
                    int(expanded["bno_sys_cal"]),
                    int(expanded["bno_gyro_cal"]),
                    int(expanded["bno_accel_cal"]),
                    int(expanded["bno_mag_cal"]),
                )
                >= 2,
            )
            expanded.setdefault("heading_reliable", int(expanded["bno_mag_cal"]) >= 2)
        if any(key in expanded for key in ("temperature_c", "humidity_pct", "eco2_ppm", "tvoc_ppb", "aqi")):
            expanded.setdefault("environment_valid", True)
        expanded.setdefault("estimated_altitude_m", expanded.get("baro_altitude_relative_m", 0))
        return expanded

    async def _handle_mavlink_message(self, msg: object) -> None:
        msg_type = msg.get_type()
        if msg_type.startswith("UNKNOWN"):
            return

        updated = self._apply_mavlink_message(msg)
        if not updated:
            return

        now = time.monotonic()
        self._packet_count += 1
        self._last_packet_monotonic = now
        self._mav_sample.rf_online = True
        self._mav_sample.received_via_rf = True
        self._mav_sample.packet_rate_hz = self.packet_rate_hz
        self._mav_sample.drop_count = self._drop_count
        self._mav_sample.last_packet_age_ms = 0
        self._mav_sample.rf_rx_timestamp = datetime.now(timezone.utc)

        if now - self._last_broadcast_monotonic < 0.04:
            return

        self._last_broadcast_monotonic = now
        merged = self.merger.ingest(self._mav_sample.model_copy(deep=True), "RF")
        self._latest_rf_sample = merged
        self._queue_telemetry_broadcast(merged)
        await self._publish_link_status()

    def _queue_telemetry_broadcast(self, sample: TelemetrySample) -> None:
        self._pending_telemetry_broadcast = {"type": "telemetry_update", "payload": sample.model_dump(mode="json")}
        if self._telemetry_broadcast_task is None or self._telemetry_broadcast_task.done():
            self._telemetry_broadcast_task = asyncio.create_task(self._telemetry_broadcast_loop())

    async def _telemetry_broadcast_loop(self) -> None:
        while self._pending_telemetry_broadcast is not None:
            message = self._pending_telemetry_broadcast
            self._pending_telemetry_broadcast = None
            self._schedule_broadcast(message)
            await asyncio.sleep(0.25)

    def _schedule_broadcast(self, message: dict) -> None:
        if len(self._broadcast_tasks) > 3:
            return
        task = asyncio.create_task(self.ws.broadcast(message))
        self._broadcast_tasks.add(task)
        task.add_done_callback(self._broadcast_tasks.discard)

    def _apply_mavlink_message(self, msg: object) -> bool:
        msg_type = msg.get_type()
        self._mav_sample.sequence = int(getattr(msg, "_header", object()).seq or self._mav_sample.sequence + 1)
        self._mav_sample.time_boot_ms = int(getattr(msg, "time_boot_ms", self._mav_sample.time_boot_ms))

        if msg_type == "ATTITUDE":
            self._mav_sample.roll_deg = math.degrees(float(msg.roll))
            self._mav_sample.pitch_deg = math.degrees(float(msg.pitch))
            self._mav_sample.yaw_deg = math.degrees(float(msg.yaw)) % 360
            self._mav_sample.roll_rate_rad_s = float(msg.rollspeed)
            self._mav_sample.pitch_rate_rad_s = float(msg.pitchspeed)
            self._mav_sample.yaw_rate_rad_s = float(msg.yawspeed)
            return True

        if msg_type == "GLOBAL_POSITION_INT":
            if msg.lat or msg.lon:
                self._mav_sample.latitude_deg = msg.lat / 1e7
                self._mav_sample.longitude_deg = msg.lon / 1e7
            self._mav_sample.gps_altitude_m = msg.alt / 1000
            self._mav_sample.baro_altitude_relative_m = msg.relative_alt / 1000
            self._mav_sample.estimated_altitude_m = msg.relative_alt / 1000
            self._mav_sample.ground_speed_mps = math.hypot(msg.vx, msg.vy) / 100
            self._mav_sample.vertical_speed_mps = -(msg.vz / 100)
            if msg.hdg != 65535:
                self._mav_sample.course_deg = msg.hdg / 100
            return True

        if msg_type == "GPS_RAW_INT":
            if msg.lat or msg.lon:
                self._mav_sample.latitude_deg = msg.lat / 1e7
                self._mav_sample.longitude_deg = msg.lon / 1e7
            self._mav_sample.gps_altitude_m = msg.alt / 1000
            self._mav_sample.satellites = int(msg.satellites_visible)
            self._mav_sample.hdop = round(msg.eph / 100, 2) if msg.eph not in (0, 65535, 9999) else 99.9
            self._mav_sample.gps_valid = msg.fix_type >= 3
            self._mav_sample.fix_type = self._gps_fix_label(int(msg.fix_type))
            return True

        if msg_type == "SYS_STATUS":
            self._mav_sample.battery_voltage_v = msg.voltage_battery / 1000
            self._mav_sample.battery_percent = max(0, int(msg.battery_remaining))
            self._mav_sample.battery_low = self._mav_sample.battery_percent <= 20
            return True

        if msg_type == "NAMED_VALUE_FLOAT":
            name = bytes(msg.name).split(b"\0", 1)[0].decode("ascii", errors="ignore") if isinstance(msg.name, bytes) else str(msg.name).strip("\0")
            self._apply_named_value(name, float(msg.value))
            return True

        return False

    def _apply_named_value(self, name: str, value: float) -> None:
        fields: dict[str, tuple[str, type]] = {
            "PRESS_PA": ("pressure_pa", float),
            "BMP_TEMP": ("bmp_temperature_c", float),
            "INT_TEMP": ("internal_temperature_c", float),
            "BARO_ALT": ("baro_altitude_relative_m", float),
            "VSPD": ("vertical_speed_mps", float),
            "BATT_MIN": ("battery_min_voltage_v", float),
            "BNO_SYS": ("bno_sys_cal", int),
            "BNO_GYRO": ("bno_gyro_cal", int),
            "BNO_ACCEL": ("bno_accel_cal", int),
            "BNO_MAG": ("bno_mag_cal", int),
            "SERVO_DEG": ("servo_angle_deg", int),
            "M1_US": ("motor1_us", int),
            "M2_US": ("motor2_us", int),
            "M3_US": ("motor3_us", int),
            "M4_US": ("motor4_us", int),
            "TEMP_C": ("temperature_c", float),
            "HUM_PCT": ("humidity_pct", float),
            "ECO2": ("eco2_ppm", int),
            "TVOC": ("tvoc_ppb", int),
            "AQI": ("aqi", int),
        }
        if name == "BNO_OK":
            self._mav_sample.bno_valid = value >= 0.5
            self._mav_sample.heading_reliable = value >= 0.5
            return
        if name == "BATT_V":
            self._mav_sample.battery_voltage_v = value
            return
        if name in fields:
            attr, cast = fields[name]
            setattr(self._mav_sample, attr, cast(round(value) if cast is int else value))
            if name == "BMP_TEMP":
                self._mav_sample.internal_temperature_c = value
            if name == "BARO_ALT":
                self._mav_sample.estimated_altitude_m = value
            if name in {"TEMP_C", "HUM_PCT", "ECO2", "TVOC", "AQI"}:
                self._mav_sample.environment_valid = True

    @staticmethod
    def _gps_fix_label(fix_type: int) -> str:
        return {
            0: "NO_GPS",
            1: "NO_FIX",
            2: "2D Fix",
            3: "3D Fix",
            4: "DGPS",
            5: "RTK_FLOAT",
            6: "RTK_FIXED",
        }.get(fix_type, "NO_FIX")

    @property
    def packet_rate_hz(self) -> float:
        elapsed = max(0.1, time.monotonic() - self._started_monotonic)
        return round(self._packet_count / elapsed, 2)

    async def _publish_link_status(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_link_broadcast_monotonic < 0.5:
            return
        self._last_link_broadcast_monotonic = now
        age_ms = int((time.monotonic() - self._last_packet_monotonic) * 1000) if self._last_packet_monotonic else 0
        online = self.connected and (not self._last_packet_monotonic or age_ms <= int(self.config.serial.timeout_s * 1000))
        if self._latest_rf_sample:
            self._latest_rf_sample.rf_online = online
            self._latest_rf_sample.packet_rate_hz = self.packet_rate_hz
            self._latest_rf_sample.drop_count = self._drop_count
            self._latest_rf_sample.last_packet_age_ms = age_ms
        latest = self.merger.latest
        rf_changed = False
        if latest:
            rf_changed = latest.rf_online != online
            latest.rf_online = online
            latest.packet_rate_hz = self.packet_rate_hz
            latest.drop_count = self._drop_count
            latest.last_packet_age_ms = age_ms
            if rf_changed:
                self._queue_telemetry_broadcast(latest)
        mqtt_online = bool(latest and latest.mqtt_connected)
        await self.ws.broadcast(
            {
                "type": "link_update",
                "payload": {
                    "rf": {
                        "online": online,
                        "latency_ms": self._latest_rf_sample.rf_latency_ms if self._latest_rf_sample else None,
                        "packets": self._packet_count,
                        "loss": self._drop_count,
                        "port": self.config.serial.port,
                    },
                    "mqtt": {
                        "online": mqtt_online,
                        "latency_ms": latest.mqtt_latency_ms if latest else None,
                        "packets": 0,
                        "loss": 0,
                    },
                    "gsm": {"online": False, "rssi": None, "operator": None},
                },
            }
        )
