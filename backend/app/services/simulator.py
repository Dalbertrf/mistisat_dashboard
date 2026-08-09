from __future__ import annotations

import asyncio
import math
import time
from datetime import datetime, timezone

from app.config import StationConfig
from app.schemas.telemetry import TelemetrySample
from app.services.image_service import ImageService
from app.services.mission_logger import MissionLogger
from app.services.telemetry_merger import TelemetryMerger
from app.websocket.manager import WebSocketManager


class TelemetrySimulator:
    def __init__(
        self,
        config: StationConfig,
        merger: TelemetryMerger,
        ws: WebSocketManager,
        logger: MissionLogger,
        image_service: ImageService,
    ) -> None:
        self.config = config
        self.merger = merger
        self.ws = ws
        self.logger = logger
        self.image_service = image_service
        self._task: asyncio.Task | None = None
        self._running = False
        self._start = time.monotonic()
        self._sequence = 0
        self._last_state = "BOOT"

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._running = True
            self._task = asyncio.create_task(self._loop())
            self.logger.log("SIM_STARTED", "Simulador de vuelo iniciado", "INFO", "SIM")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            await asyncio.wait([self._task], timeout=1)

    async def _loop(self) -> None:
        while self._running:
            sample = self._sample()
            source = "SIM"
            merged = self.merger.ingest(sample, source)
            await self.ws.broadcast({"type": "telemetry_update", "payload": merged.model_dump(mode="json")})
            await self.ws.broadcast({"type": "link_update", "payload": self.link_status()})
            event = self._state_event(merged.flight_state)
            if event:
                await self.ws.broadcast({"type": "event", "payload": event.model_dump(mode="json")})
            image = self.image_service.maybe_create_simulated_image(merged)
            if image:
                event = self.logger.log("IMAGE_UPLOADED", f"Imagen {image.image_id} recibida por MQTT", "INFO", "RPI")
                await self.ws.broadcast({"type": "image_update", "payload": image.model_dump(mode="json")})
                await self.ws.broadcast({"type": "event", "payload": event.model_dump(mode="json")})
            await asyncio.sleep(1 / max(1, self.config.simulator.frequency_hz))

    def _sample(self) -> TelemetrySample:
        elapsed = time.monotonic() - self._start
        self._sequence += 1
        state, altitude, vertical_speed = self._profile(elapsed)
        angle = elapsed / 38
        lat = -16.398451 + math.sin(angle) * 0.0032
        lon = -71.535112 + math.cos(angle) * 0.0037
        battery = max(62, 96 - elapsed * 0.035)
        servo = 180
        parachute = "INITIAL_SAFE"
        arms = "CLOSED"
        motors = False
        motor_pwm = 1000
        if state in {"PARACHUTE_DEPLOY", "PARACHUTE_DESCENT"}:
            servo = 50
            parachute = "PARACHUTE_RELEASED"
        if state in {"ARMS_DEPLOY", "CONTROLLED_DESCENT", "LANDED"}:
            servo = 0
            parachute = "PARACHUTE_RELEASED"
            arms = "OPEN"
        if state == "CONTROLLED_DESCENT":
            motors = True
            motor_pwm = 1280 + int(math.sin(elapsed * 2) * 80)
        bmp_temperature_c = 22.0 - altitude * 0.006
        ambient_temperature_c = 24.6 + math.sin(elapsed / 8) * 1.2
        return TelemetrySample(
            sequence=self._sequence,
            time_boot_ms=int(elapsed * 1000),
            gps_utc=datetime.now(timezone.utc),
            mission_id=self.config.mission_id,
            vehicle_id=self.config.vehicle_id,
            flight_state=state,  # type: ignore[arg-type]
            previous_state=self._last_state if self._last_state != state else None,  # type: ignore[arg-type]
            state_time_ms=int(elapsed * 1000),
            armed=state not in {"BOOT", "SELF_TEST", "SAFE", "LANDED"},
            roll_deg=math.sin(elapsed * 0.9) * 8,
            pitch_deg=math.cos(elapsed * 0.7) * 5,
            yaw_deg=(elapsed * 11) % 360,
            roll_rate_rad_s=math.sin(elapsed) * 0.08,
            pitch_rate_rad_s=math.cos(elapsed) * 0.06,
            yaw_rate_rad_s=0.11,
            latitude_deg=lat,
            longitude_deg=lon,
            gps_altitude_m=altitude + 1.7,
            baro_altitude_relative_m=altitude,
            estimated_altitude_m=altitude + math.sin(elapsed) * 0.4,
            vertical_speed_mps=vertical_speed,
            ground_speed_mps=10 + math.sin(elapsed / 3) * 2,
            course_deg=(elapsed * 9 + 120) % 360,
            satellites=12,
            hdop=0.8,
            fix_type="3D Fix",
            gps_valid=True,
            pressure_pa=101240 - altitude * 12,
            bmp_temperature_c=bmp_temperature_c,
            internal_temperature_c=bmp_temperature_c,
            battery_voltage_v=round(6.4 + battery / 100 * 2.0, 2),
            battery_min_voltage_v=round(6.4 + battery / 100 * 1.95, 2),
            battery_percent=int(battery),
            battery_low=battery < 25,
            servo_angle_deg=servo,
            servo_target_deg=servo,
            parachute_state=parachute,
            arms_state=arms,
            motors_armed=motors,
            motor1_us=motor_pwm,
            motor2_us=motor_pwm + 10,
            motor3_us=motor_pwm - 8,
            motor4_us=motor_pwm + 4,
            temperature_c=ambient_temperature_c,
            humidity_pct=42 + math.cos(elapsed / 10) * 4,
            eco2_ppm=430 + int(math.sin(elapsed / 6) * 34),
            tvoc_ppb=14 + int(math.cos(elapsed / 7) * 5),
            aqi=1 if elapsed % 80 < 60 else 2,
            environment_valid=True,
            bno_sys_cal=3,
            bno_gyro_cal=3,
            bno_accel_cal=3,
            bno_mag_cal=3,
            bno_valid=True,
            heading_reliable=True,
            rpi_online=True,
            camera_ok=True,
            storage_ok=True,
            gsm_connected=True,
            mqtt_connected=True,
            rf_online=True,
            packet_rate_hz=float(self.config.simulator.frequency_hz),
            rf_rssi=-72,
            pending_images=7 + (self._sequence % 3),
            last_image_id=f"IMG_{self._sequence - self._sequence % 75:06d}" if self._sequence > 75 else None,
        )

    def _profile(self, elapsed: float) -> tuple[str, float, float]:
        if elapsed < 4:
            return "BOOT", 0, 0
        if elapsed < 8:
            return "SELF_TEST", 0, 0
        if elapsed < 14:
            return "ASCENT", (elapsed - 8) * 14, 14
        if elapsed < 18:
            return "FREE_FALL", 84 - (elapsed - 14) * 13, -13
        if elapsed < 22:
            return "PARACHUTE_DEPLOY", 32 - (elapsed - 18) * 3, -3
        if elapsed < 35:
            return "PARACHUTE_DESCENT", max(10, 20 - (elapsed - 22) * 1.0), -1
        if elapsed < 42:
            return "ARMS_DEPLOY", 10, -0.4
        if elapsed < 62:
            return "CONTROLLED_DESCENT", max(0, 10 - (elapsed - 42) * 0.5), -0.5
        return "LANDED", 0, 0

    def _state_event(self, state: str):
        if state == self._last_state:
            return None
        self._last_state = state
        return self.logger.log("STATE_CHANGE", f"Estado de vuelo: {state}", "INFO", "SIM")

    def link_status(self) -> dict:
        return {
            "rf": {"online": self.config.simulator.publish_rf, "latency_ms": 35, "packets": self._sequence, "loss": 0},
            "mqtt": {"online": self.config.simulator.publish_mqtt, "latency_ms": 245, "packets": self._sequence, "loss": 0},
            "gsm": {"online": True, "rssi": -67, "operator": "Movistar"},
        }
