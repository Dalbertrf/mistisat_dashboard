from __future__ import annotations

import csv
import io
import json
import sqlite3

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from serial import Serial
from serial.tools import list_ports
from sqlalchemy.orm import Session

from app.config import StationConfig, load_config, save_config
from app.database.session import SessionLocal, db_path
from app.models.records import CommandORM, EventORM, ImageORM, TelemetrySampleORM
from app.schemas.commands import CommandCreate, CommandRecord
from app.services.command_service import CommandService
from app.services.image_service import ImageService
from app.services.mission_logger import MissionLogger
from app.services.telemetry_merger import TelemetryMerger


router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def bind_services(merger: TelemetryMerger, logger: MissionLogger, commands: CommandService, images: ImageService, rf_receiver=None, mqtt_client=None) -> None:
    router.merger = merger  # type: ignore[attr-defined]
    router.logger = logger  # type: ignore[attr-defined]
    router.commands = commands  # type: ignore[attr-defined]
    router.images = images  # type: ignore[attr-defined]
    router.rf_receiver = rf_receiver  # type: ignore[attr-defined]
    router.mqtt_client = mqtt_client  # type: ignore[attr-defined]


@router.get("/health")
def health() -> dict:
    return {"status": "OK", "database": str(db_path()), "simulator": load_config().simulator.enabled}


@router.get("/config")
def get_config() -> StationConfig:
    return load_config()


@router.put("/config")
def put_config(config: StationConfig) -> StationConfig:
    saved = save_config(config)
    router.logger.log("CONFIG_UPDATED", "Configuracion local actualizada", "INFO", "BASE")  # type: ignore[attr-defined]
    return saved


@router.get("/telemetry/latest")
def latest_telemetry(db: Session = Depends(get_db)):
    latest = router.merger.latest  # type: ignore[attr-defined]
    if latest:
        return latest
    row = db.query(TelemetrySampleORM).order_by(TelemetrySampleORM.base_rx_timestamp.desc(), TelemetrySampleORM.sequence.desc()).first()
    return row.payload if row else None


@router.get("/telemetry/history")
def telemetry_history(limit: int = 300, db: Session = Depends(get_db)):
    history = router.merger.history(limit)  # type: ignore[attr-defined]
    if history:
        return history
    rows = (
        db.query(TelemetrySampleORM)
        .order_by(TelemetrySampleORM.base_rx_timestamp.desc(), TelemetrySampleORM.sequence.desc())
        .limit(limit)
        .all()
    )
    return [row.payload for row in reversed(rows)]


@router.get("/telemetry/rf.csv")
def telemetry_rf_csv(db: Session = Depends(get_db)):
    rows = db.query(TelemetrySampleORM).filter(TelemetrySampleORM.received_via_rf.is_(True)).order_by(TelemetrySampleORM.base_rx_timestamp, TelemetrySampleORM.sequence).all()
    payloads: list[tuple[str, dict]] = []
    keys: list[str] = []
    seen: set[str] = set()
    for row in rows:
        payload = row.payload
        if isinstance(payload, str):
            payload = json.loads(payload)
        payload = payload or {}
        payloads.append((row.base_rx_timestamp.isoformat(sep=" "), payload))
        for key in payload:
            if key not in seen:
                seen.add(key)
                keys.append(key)

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=["timestamp", *keys])
    writer.writeheader()
    for timestamp, payload in payloads:
        record = {"timestamp": timestamp}
        record.update(payload)
        writer.writerow(record)
    buffer.seek(0)

    headers = {"Content-Disposition": 'attachment; filename="mistisat_rf_telemetry.csv"'}
    return StreamingResponse(iter([buffer.getvalue()]), media_type="text/csv", headers=headers)


@router.get("/telemetry/rf-fast.csv")
def telemetry_rf_fast_csv():
    return build_rf_csv_response()


@router.get("/events")
def events(limit: int = 100):
    return router.logger.recent(limit)  # type: ignore[attr-defined]


@router.get("/images")
def images():
    return router.images.list()  # type: ignore[attr-defined]


@router.post("/commands")
def create_command(payload: CommandCreate, db: Session = Depends(get_db)):
    command = router.commands.issue(payload)  # type: ignore[attr-defined]
    cfg = load_config()
    if command.status != "REJECTED" and payload.command_type in {"MOTOR_SET_PWM", "MOTOR_TEST", "MOTORS_START"} and not cfg.maintenance_mode:
        command.status = "REJECTED"
        command.ack_message = "Activa modo mantenimiento para probar motores"
        router.logger.log("COMMAND_REJECTED", f"{payload.command_type} bloqueado: mantenimiento inactivo", "WARNING", "COMMAND")  # type: ignore[attr-defined]
    elif command.status != "REJECTED":
        sent = send_command_rf(command)
        command.status = "SENT" if sent else "FAILED"
        command.ack_message = "Comando enviado por RF" if sent else "RF no disponible para enviar comando"
    db.merge(
        CommandORM(
            command_id=command.command_id,
            issued_at_utc=command.issued_at_utc.replace(tzinfo=None),
            vehicle_id=command.vehicle_id,
            boot_id=command.boot_id,
            command_type=command.command_type,
            status=command.status,
            transport=command.transport,
            payload=command.model_dump(mode="json"),
        )
    )
    db.commit()
    return command


def send_command_rf(command: CommandRecord) -> bool:
    rf_receiver = getattr(router, "rf_receiver", None)
    if not rf_receiver:
        return False
    payload = {"cmd": command.command_type, **command.parameters}
    return bool(rf_receiver.send_command(payload))


@router.get("/commands")
def list_commands():
    return router.commands.list()  # type: ignore[attr-defined]


@router.get("/links")
def links() -> dict:
    latest = router.merger.latest  # type: ignore[attr-defined]
    mqtt_client = getattr(router, "mqtt_client", None)
    mqtt_online = bool((mqtt_client and mqtt_client.connected) or (latest and latest.mqtt_connected))
    return {
        "rf": {"online": bool(latest and latest.rf_online), "latency_ms": latest.rf_latency_ms if latest else None},
        "mqtt": {"online": mqtt_online, "latency_ms": latest.mqtt_latency_ms if latest else None},
        "gsm": {"online": bool(latest and latest.gsm_connected), "rssi": latest.gsm_rssi if latest else None},
    }


@router.post("/mission/start")
def mission_start():
    event = router.logger.log("MISSION_START", "Grabacion de mision iniciada", "INFO", "BASE")  # type: ignore[attr-defined]
    return {"status": "started", "event": event}


@router.post("/mission/stop")
def mission_stop():
    event = router.logger.log("MISSION_STOP", "Mision cerrada", "INFO", "BASE")  # type: ignore[attr-defined]
    return {"status": "stopped", "event": event}


@router.post("/test/serial")
def test_serial() -> dict:
    cfg = load_config()
    ports = [port.device for port in list_ports.comports()]
    try:
        with Serial(cfg.serial.port, cfg.serial.baudrate, timeout=0.5):
            pass
    except Exception as exc:
        return {"ok": False, "port": cfg.serial.port, "available_ports": ports, "message": str(exc)}
    return {"ok": True, "port": cfg.serial.port, "available_ports": ports, "message": "Puerto serie disponible"}


@router.post("/test/mqtt")
def test_mqtt() -> dict:
    cfg = load_config()
    return {"ok": False, "host": cfg.mqtt.host, "message": "Adaptador preparado; conexion real pendiente"}


def persist_snapshot(db: Session, merger: TelemetryMerger, logger: MissionLogger, images: ImageService) -> None:
    latest = merger.latest
    if latest:
        db.merge(
            TelemetrySampleORM(
                vehicle_id=latest.vehicle_id,
                boot_id=latest.boot_id,
                sequence=latest.sequence,
                time_boot_ms=latest.time_boot_ms,
                mission_id=latest.mission_id,
                base_rx_timestamp=latest.base_rx_timestamp.replace(tzinfo=None),
                received_via_rf=latest.received_via_rf,
                received_via_mqtt=latest.received_via_mqtt,
                flight_state=latest.flight_state,
                latitude_deg=latest.latitude_deg,
                longitude_deg=latest.longitude_deg,
                estimated_altitude_m=latest.estimated_altitude_m,
                roll_deg=latest.roll_deg,
                pitch_deg=latest.pitch_deg,
                yaw_deg=latest.yaw_deg,
                payload=latest.model_dump(mode="json"),
            )
        )
    for event in logger.recent(20):
        db.merge(
            EventORM(
                id=event.id,
                timestamp=event.timestamp.replace(tzinfo=None),
                severity=event.severity,
                source=event.source,
                type=event.type,
                description=event.description,
            )
        )
    for image in images.list():
        db.merge(
            ImageORM(
                image_id=image.image_id,
                capture_sequence=image.capture_sequence,
                capture_utc=image.capture_utc.replace(tzinfo=None),
                latitude=image.latitude,
                longitude=image.longitude,
                altitude=image.altitude,
                mining_detected=image.mining_detected,
                mining_score=image.mining_score,
                thumbnail_url=image.thumbnail_url,
                preview_url=image.preview_url,
                payload=image.model_dump(mode="json"),
            )
        )
    db.commit()


def build_rf_csv_response() -> StreamingResponse:
    con = sqlite3.connect(db_path())
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "select base_rx_timestamp, payload from telemetry_samples "
            "where received_via_rf = 1 order by base_rx_timestamp, sequence"
        ).fetchall()
    finally:
        con.close()

    payloads: list[tuple[str, dict]] = []
    keys: list[str] = []
    seen: set[str] = set()
    for row in rows:
        payload = json.loads(row["payload"] or "{}")
        payloads.append((row["base_rx_timestamp"], payload))
        for key in payload:
            if key not in seen:
                seen.add(key)
                keys.append(key)

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=["timestamp", *keys])
    writer.writeheader()
    for timestamp, payload in payloads:
        record = {"timestamp": timestamp}
        record.update(payload)
        writer.writerow(record)
    buffer.seek(0)

    headers = {"Content-Disposition": 'attachment; filename="mistisat_rf_telemetry.csv"'}
    return StreamingResponse(iter([buffer.getvalue()]), media_type="text/csv", headers=headers)
