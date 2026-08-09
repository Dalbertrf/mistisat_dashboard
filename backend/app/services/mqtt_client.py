from __future__ import annotations

import asyncio
import json
import os
import ssl
import threading
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

from app.config import StationConfig
from app.schemas.telemetry import TelemetrySample
from app.services.mission_logger import MissionLogger
from app.services.telemetry_merger import TelemetryMerger
from app.websocket.manager import WebSocketManager


class MqttTelemetryClient:
    """HiveMQ telemetry subscriber for Raspberry-published MISTISAT frames."""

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
        self._client: mqtt.Client | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()
        self._packet_count = 0
        self._drop_count = 0
        self._last_packet_monotonic = 0.0

    async def start(self) -> None:
        if not self.config.mqtt.enabled:
            return
        self._loop = asyncio.get_running_loop()
        try:
            self._client = self._build_client()
            self._client.connect(self.config.mqtt.host, self.config.mqtt.port, keepalive=self.config.mqtt.keepalive_s)
            self._client.loop_start()
        except Exception as exc:
            self.connected = False
            self.logger.log("MQTT_CONNECT_FAILED", f"MQTT no conectado: {exc}", "WARNING", "MQTT")

    async def stop(self) -> None:
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
        self.connected = False

    def _build_client(self) -> mqtt.Client:
        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.config.mqtt.client_id)
        except AttributeError:
            client = mqtt.Client(client_id=self.config.mqtt.client_id)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        if self.config.mqtt.tls:
            client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLSv1_2)
        password = self.config.mqtt.password or os.getenv(self.config.mqtt.password_env)
        if self.config.mqtt.username:
            client.username_pw_set(self.config.mqtt.username, password)
        return client

    def _telemetry_topic(self) -> str:
        base = self.config.mqtt.topic_base.format(vehicle_id=self.config.vehicle_id).strip("/")
        if base.endswith("/telemetria"):
            return base
        return f"{base}/telemetria"

    def _on_connect(self, client, userdata, flags, rc, properties=None) -> None:
        if rc == 0:
            self.connected = True
            client.subscribe(self._telemetry_topic(), qos=self.config.mqtt.qos)
            self.logger.log("MQTT_CONNECTED", f"MQTT conectado a {self.config.mqtt.host}", "INFO", "MQTT")
            self._publish_link_status()
        else:
            self.connected = False
            self.logger.log("MQTT_CONNECT_FAILED", f"MQTT rechazo conexion: {rc}", "WARNING", "MQTT")

    def _on_disconnect(self, client, userdata, flags=None, rc=0, properties=None) -> None:
        self.connected = False
        self._publish_link_status()

    def _on_message(self, client, userdata, msg) -> None:
        try:
            payload = json.loads(msg.payload.decode("utf-8", errors="ignore"))
            if payload.get("type") == "pi_status":
                payload = self._expand_json_payload(payload)
                self._publish_link_status(payload)
                return
            payload = self._expand_json_payload(payload)
            sample = TelemetrySample.model_validate(payload)
        except Exception:
            with self._lock:
                self._drop_count += 1
            return

        with self._lock:
            self._packet_count += 1
            self._last_packet_monotonic = time.monotonic()

        sample.received_via_mqtt = True
        sample.mqtt_connected = True
        sample.mqtt_rx_timestamp = datetime.now(timezone.utc)
        merged = self.merger.ingest(sample, "MQTT")
        self._schedule_ws({"type": "telemetry_update", "payload": merged.model_dump(mode="json")})
        self._publish_link_status()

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
            "fix": "fix_type",
            "lat": "latitude_deg",
            "lon": "longitude_deg",
            "ga": "gps_altitude_m",
            "gs": "ground_speed_mps",
            "sat": "satellites",
            "hd": "hdop",
            "pa": "pressure_pa",
            "bt": "bmp_temperature_c",
            "it": "internal_temperature_c",
            "ba": "baro_altitude_relative_m",
            "vs": "vertical_speed_mps",
            "bv": "battery_voltage_v",
            "bm": "battery_min_voltage_v",
            "bp": "battery_percent",
            "tc": "temperature_c",
            "hu": "humidity_pct",
            "co2": "eco2_ppm",
            "tv": "tvoc_ppb",
            "aq": "aqi",
            "ev": "environment_valid",
            "ens": "ens_status",
            "cam": "camera_ok",
            "rpi": "rpi_online",
            "mqtt": "mqtt_connected",
        }
        expanded = dict(payload)
        for short_name, long_name in aliases.items():
            if short_name in payload and long_name not in expanded:
                expanded[long_name] = payload[short_name]
        expanded.setdefault("mqtt_connected", True)
        expanded.setdefault("received_via_mqtt", True)
        expanded.setdefault("estimated_altitude_m", expanded.get("baro_altitude_relative_m", 0))
        if "bmp_temperature_c" in expanded and "internal_temperature_c" not in expanded:
            expanded["internal_temperature_c"] = expanded["bmp_temperature_c"]
        if "fix_type" in expanded and "gps_valid" not in expanded:
            expanded["gps_valid"] = expanded["fix_type"] not in {"NO_FIX", "NO_GPS", ""}
        if any(key in expanded for key in ("temperature_c", "humidity_pct", "eco2_ppm", "tvoc_ppb", "aqi")):
            expanded.setdefault("environment_valid", True)
        return expanded

    def _publish_link_status(self, pi_status: dict | None = None) -> None:
        with self._lock:
            age_ms = int((time.monotonic() - self._last_packet_monotonic) * 1000) if self._last_packet_monotonic else 0
            packets = self._packet_count
            loss = self._drop_count
        online = self.connected
        if self.merger.latest:
            self.merger.latest.mqtt_connected = online
        self._schedule_ws(
            {
                "type": "link_update",
                "payload": {
                    "mqtt": {
                        "online": online,
                        "latency_ms": self.merger.latest.mqtt_latency_ms if self.merger.latest else None,
                        "packets": packets,
                        "loss": loss,
                        "age_ms": age_ms,
                        "host": self.config.mqtt.host,
                        "pi_status": pi_status,
                    }
                },
            }
        )

    def _schedule_ws(self, message: dict) -> None:
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self.ws.broadcast(message), self._loop)
