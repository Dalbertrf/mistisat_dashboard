from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import bind_services, build_rf_csv_response, persist_snapshot, router
from app.config import load_config
from app.database.session import SessionLocal, init_db
from app.services.command_service import CommandService
from app.services.image_service import ImageService
from app.services.mission_logger import MissionLogger
from app.services.mqtt_client import MqttTelemetryClient
from app.services.serial_mavlink import SerialMavlinkReceiver
from app.services.simulator import TelemetrySimulator
from app.services.telemetry_merger import TelemetryMerger
from app.websocket.manager import WebSocketManager


config = load_config()
ws_manager = WebSocketManager()
logger = MissionLogger()
merger = TelemetryMerger()
image_service = ImageService()
command_service = CommandService(logger)
simulator = TelemetrySimulator(config, merger, ws_manager, logger, image_service)
rf_receiver = SerialMavlinkReceiver(config, merger, ws_manager, logger)
mqtt_client = MqttTelemetryClient(config, merger, ws_manager, logger)
bind_services(merger, logger, command_service, image_service, rf_receiver, mqtt_client)


async def persistence_loop() -> None:
    while True:
        await asyncio.sleep(2)
        db = SessionLocal()
        try:
            persist_snapshot(db, merger, logger, image_service)
        finally:
            db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    persist_task = asyncio.create_task(persistence_loop())
    if config.serial.enabled:
        rf_receiver.start()
    if config.mqtt.enabled:
        await mqtt_client.start()
    if config.simulator.enabled:
        simulator.start()
    yield
    await mqtt_client.stop()
    await rf_receiver.stop()
    await simulator.stop()
    persist_task.cancel()


app = FastAPI(title="MISTISAT Ground Station", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router, prefix="/api")


@app.websocket("/ws/telemetry")
async def telemetry_ws(websocket: WebSocket) -> None:
    await ws_manager.connect(websocket)
    try:
        latest = merger.latest
        if latest:
            await websocket.send_json({"type": "telemetry_update", "payload": latest.model_dump(mode="json")})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)


@app.get("/")
def root() -> dict:
    return {"name": "MISTISAT Ground Station", "api": "/api/health", "ws": "/ws/telemetry"}


@app.get("/api/telemetry/rf.csv")
def telemetry_rf_csv():
    return build_rf_csv_response()
