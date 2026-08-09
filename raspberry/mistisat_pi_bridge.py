from __future__ import annotations

import csv
import json
import ssl
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
import serial
from smbus2 import SMBus, i2c_msg


UART_PORT = "/dev/serial0"
UART_BAUD = 115200

MQTT_BROKER = "8555c690e3284926ad38522cb0217fe1.s1.eu.hivemq.cloud"
MQTT_PORT = 8883
MQTT_USER = "mistisat"
MQTT_PASSWORD = "123456789"
MQTT_CLIENT_ID = "RaspberryPi_ZeroW"
TOPIC_PUBLICAR = "mistisat/telemetria"
TOPIC_SUSCRIBIR = "mistisat/comandos"

I2C_BUS = 1
AHT21_ADDR = 0x38
ENS160_ADDR = 0x53

ENV_PERIOD_S = 1.0
MQTT_PERIOD_S = 1.0
STATUS_PERIOD_S = 1.0
ESP_OFFLINE_S = 3.0
LOG_DIR = Path.home() / "mistisat_logs"
CSV_FIELDS = [
    "logged_utc",
    "type",
    "v",
    "b",
    "q",
    "t",
    "r",
    "p",
    "y",
    "lat",
    "lon",
    "ga",
    "sat",
    "fix",
    "bv",
    "bp",
    "pa",
    "ba",
    "tc",
    "hu",
    "co2",
    "tv",
    "aq",
    "ens",
    "cam",
    "rpi",
    "esp",
    "mqtt",
]


def ens_status_text(status: int | None) -> str:
    states = {
        0: "NORMAL",
        1: "WARM-UP",
        2: "INITIAL STARTUP",
        3: "INVALID",
    }
    return states.get(status, "UNKNOWN")


class EnvironmentSensors:
    def __init__(self) -> None:
        self.bus = SMBus(I2C_BUS)

    def close(self) -> None:
        self.bus.close()

    def aht21_status(self) -> int:
        msg = i2c_msg.read(AHT21_ADDR, 1)
        self.bus.i2c_rdwr(msg)
        return list(msg)[0]

    def init_aht21(self) -> None:
        status = self.aht21_status()
        if (status & 0x08) == 0:
            cmd = i2c_msg.write(AHT21_ADDR, [0xBE, 0x08, 0x00])
            self.bus.i2c_rdwr(cmd)
            time.sleep(0.02)
        print("AHT21: OK")

    def read_aht21(self) -> tuple[float, float]:
        trigger = i2c_msg.write(AHT21_ADDR, [0xAC, 0x33, 0x00])
        self.bus.i2c_rdwr(trigger)
        time.sleep(0.085)
        read = i2c_msg.read(AHT21_ADDR, 6)
        self.bus.i2c_rdwr(read)
        data = list(read)

        raw_humidity = (data[1] << 12) | (data[2] << 4) | (data[3] >> 4)
        humidity = raw_humidity / 1048576.0 * 100.0

        raw_temperature = ((data[3] & 0x0F) << 16) | (data[4] << 8) | data[5]
        temperature = raw_temperature / 1048576.0 * 200.0 - 50.0
        return temperature, humidity

    def init_ens160(self) -> None:
        part = self.bus.read_i2c_block_data(ENS160_ADDR, 0x00, 2)
        part_id = part[0] | (part[1] << 8)
        print(f"ENS160 PART_ID: 0x{part_id:04X}")
        self.bus.write_byte_data(ENS160_ADDR, 0x10, 0x01)
        time.sleep(0.1)
        self.bus.write_byte_data(ENS160_ADDR, 0x10, 0x02)
        time.sleep(1)
        print("ENS160: OK")

    def compensate_ens160(self, temperature: float, humidity: float) -> None:
        temp_raw = int((temperature + 273.15) * 64)
        rh_raw = int(max(0.0, min(100.0, humidity)) * 512)
        self.bus.write_i2c_block_data(ENS160_ADDR, 0x13, [temp_raw & 0xFF, (temp_raw >> 8) & 0xFF])
        self.bus.write_i2c_block_data(ENS160_ADDR, 0x15, [rh_raw & 0xFF, (rh_raw >> 8) & 0xFF])

    def read_ens160(self) -> tuple[int, int, int, int]:
        status = self.bus.read_byte_data(ENS160_ADDR, 0x20)
        aqi = self.bus.read_byte_data(ENS160_ADDR, 0x21)
        tvoc_data = self.bus.read_i2c_block_data(ENS160_ADDR, 0x22, 2)
        eco2_data = self.bus.read_i2c_block_data(ENS160_ADDR, 0x24, 2)
        tvoc = tvoc_data[0] | (tvoc_data[1] << 8)
        eco2 = eco2_data[0] | (eco2_data[1] << 8)
        validity = (status >> 2) & 0x03
        return eco2, tvoc, aqi, validity

    def read_environment(self) -> dict:
        temperature, humidity = self.read_aht21()
        self.compensate_ens160(temperature, humidity)
        eco2, tvoc, aqi, ens_status = self.read_ens160()
        return {
            "tc": round(temperature, 2),
            "hu": round(humidity, 2),
            "co2": int(eco2),
            "tv": int(tvoc),
            "aq": int(aqi),
            "ens": ens_status_text(ens_status),
            "ev": ens_status != 3,
        }


def camera_ok() -> bool:
    return Path("/dev/video0").exists() or Path("/dev/media0").exists()


def make_mqtt_client() -> mqtt.Client:
    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=MQTT_CLIENT_ID)
    except AttributeError:
        client = mqtt.Client(client_id=MQTT_CLIENT_ID)

    def on_connect(client, userdata, flags, rc, properties=None):
        if rc == 0:
            print(f"MQTT conectado. Publicando en {TOPIC_PUBLICAR}")
            client.subscribe(TOPIC_SUSCRIBIR, qos=1)
        else:
            print(f"MQTT error de conexion: {rc}")

    def on_message(client, userdata, msg):
        try:
            payload = msg.payload.decode("utf-8", errors="ignore")
            print(f"Comando MQTT recibido en {msg.topic}: {payload}")
        except Exception as exc:
            print(f"Error leyendo comando MQTT: {exc}")

    client.on_connect = on_connect
    client.on_message = on_message
    client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLSv1_2)
    client.username_pw_set(MQTT_USER, MQTT_PASSWORD)
    return client


def read_uart_json(port: serial.Serial, buffer: bytearray) -> dict | None:
    while port.in_waiting:
        byte = port.read(1)
        if byte == b"\n":
            raw = buffer.decode("utf-8", errors="ignore").strip()
            buffer.clear()
            if raw.startswith("{"):
                try:
                    return json.loads(raw)
                except json.JSONDecodeError:
                    return None
        elif byte != b"\r":
            if len(buffer) < 1024:
                buffer.extend(byte)
            else:
                buffer.clear()
    return None


def publish(client: mqtt.Client, payload: dict) -> None:
    client.publish(TOPIC_PUBLICAR, json.dumps(payload, separators=(",", ":")), qos=1)


class LocalTelemetryLogger:
    def __init__(self, log_dir: Path = LOG_DIR) -> None:
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._day = ""
        self._jsonl = None
        self._csv_file = None
        self._csv_writer = None

    def close(self) -> None:
        if self._jsonl:
            self._jsonl.close()
        if self._csv_file:
            self._csv_file.close()

    def write(self, payload: dict) -> None:
        now = datetime.now(timezone.utc)
        day = now.strftime("%Y%m%d")
        if day != self._day:
            self._open_day(day)

        record = {"logged_utc": now.isoformat(), **payload}
        assert self._jsonl is not None
        assert self._csv_writer is not None
        self._jsonl.write(json.dumps(record, separators=(",", ":")) + "\n")
        self._jsonl.flush()
        self._csv_writer.writerow({field: record.get(field, "") for field in CSV_FIELDS})
        assert self._csv_file is not None
        self._csv_file.flush()

    def _open_day(self, day: str) -> None:
        self.close()
        self._day = day
        jsonl_path = self.log_dir / f"telemetry_{day}.jsonl"
        csv_path = self.log_dir / f"telemetry_{day}.csv"
        csv_exists = csv_path.exists() and csv_path.stat().st_size > 0
        self._jsonl = jsonl_path.open("a", encoding="utf-8")
        self._csv_file = csv_path.open("a", newline="", encoding="utf-8")
        self._csv_writer = csv.DictWriter(self._csv_file, fieldnames=CSV_FIELDS)
        if not csv_exists:
            self._csv_writer.writeheader()


def main() -> int:
    print("MISTISAT Raspberry bridge JSON UART + MQTT")
    print(f"UART: {UART_PORT} @ {UART_BAUD}")
    print(f"MQTT: {MQTT_BROKER}:{MQTT_PORT}")

    sensors = EnvironmentSensors()
    uart = serial.Serial(UART_PORT, UART_BAUD, timeout=0)
    mqtt_client = make_mqtt_client()
    local_logger = LocalTelemetryLogger()

    latest_env: dict = {"ev": False, "cam": camera_ok(), "rpi": True}
    latest_esp: dict | None = None
    last_esp_rx = 0.0
    last_env_tx = 0.0
    last_mqtt_tx = 0.0
    last_status = 0.0
    last_published_sequence: int | None = None
    uart_buffer = bytearray()

    try:
        sensors.init_aht21()
        sensors.init_ens160()
        mqtt_client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
        mqtt_client.loop_start()

        while True:
            now = time.monotonic()

            packet = read_uart_json(uart, uart_buffer)
            if packet and packet.get("type") == "esp":
                latest_esp = {k: v for k, v in packet.items() if k != "type"}
                last_esp_rx = now

            if now - last_env_tx >= ENV_PERIOD_S:
                last_env_tx = now
                try:
                    latest_env = sensors.read_environment()
                    latest_env["cam"] = camera_ok()
                    latest_env["rpi"] = True
                    uart.write((json.dumps({"type": "pi", **latest_env}, separators=(",", ":")) + "\n").encode("utf-8"))
                except OSError as exc:
                    print(f"I2C error: {exc}")
                except Exception as exc:
                    print(f"ENV error: {exc}")

            esp_online = latest_esp is not None and now - last_esp_rx <= ESP_OFFLINE_S
            if now - last_mqtt_tx >= MQTT_PERIOD_S:
                last_mqtt_tx = now
                if esp_online and latest_esp is not None:
                    sequence = int(latest_esp.get("q", -1))
                    if sequence != last_published_sequence:
                        payload = {**latest_esp, **latest_env, "esp": True, "mqtt": True}
                        local_logger.write(payload)
                        publish(mqtt_client, payload)
                        last_published_sequence = sequence
                else:
                    payload = {"type": "pi_status", **latest_env, "esp": False, "mqtt": True}
                    local_logger.write(payload)
                    publish(mqtt_client, payload)

            if now - last_status >= STATUS_PERIOD_S:
                last_status = now
                seq = latest_esp.get("q") if latest_esp else None
                print(f"ESP: {'ONLINE' if esp_online else 'OFFLINE'} | last q: {seq} | ENV: {latest_env}")

            time.sleep(0.002)

    except KeyboardInterrupt:
        print("Programa detenido.")
        return 0
    finally:
        mqtt_client.loop_stop()
        mqtt_client.disconnect()
        uart.close()
        sensors.close()
        local_logger.close()


if __name__ == "__main__":
    sys.exit(main())
