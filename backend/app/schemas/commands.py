from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


CommandType = Literal[
    "ARM",
    "DISARM",
    "PARACHUTE_RELEASE",
    "ARMS_OPEN",
    "ARMS_CLOSE",
    "CONTROL_ON",
    "CONTROL_OFF",
    "CUTTER_ACTIVATE",
    "ABORT",
    "MOTORS_START",
    "MOTORS_STOP",
    "MOTOR_SET_PWM",
    "MOTOR_TEST",
    "SET_SERVO_POSITION",
    "BNO_CALIBRATE",
    "BNO_RESET_CALIBRATION",
    "BNO_SAVE_OFFSETS",
    "BARO_ZERO",
    "SET_PID_CONFIG",
    "SET_DESCENT_CONFIG",
    "SET_MISSION_CONFIG",
    "SET_TRIM_CONFIG",
]

CommandStatus = Literal[
    "CREATED",
    "SENT",
    "RECEIVED",
    "ACCEPTED",
    "EXECUTING",
    "EXECUTED",
    "REJECTED",
    "TIMEOUT",
    "FAILED",
]


class CommandCreate(BaseModel):
    vehicle_id: int = 1
    boot_id: int | None = None
    command_type: CommandType
    parameters: dict[str, Any] = Field(default_factory=dict)
    source: Literal["UI", "API", "SIM"] = "UI"
    transport: Literal["RF_ONLY", "MQTT_ONLY", "BOTH", "AUTO"] = "AUTO"
    require_ack: bool = True
    timeout_ms: int = 5000
    confirmation_token: str | None = None


class CommandRecord(CommandCreate):
    command_id: str = Field(default_factory=lambda: str(uuid4()))
    issued_at_utc: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: CommandStatus = "CREATED"
    ack_message: str | None = None


CRITICAL_COMMANDS = {
    "ARM": "ARMAR",
    "DISARM": "DESARMAR",
    "PARACHUTE_RELEASE": "LIBERAR",
    "ARMS_OPEN": "ABRIR",
    "ARMS_CLOSE": "CERRAR",
    "CONTROL_ON": "CONTROL",
    "CONTROL_OFF": "DETENER",
    "CUTTER_ACTIVATE": "CORTAR",
    "ABORT": "ABORTAR",
    "MOTORS_START": "MOTORES",
    "MOTORS_STOP": "DETENER",
    "MOTOR_SET_PWM": "MOTOR",
    "MOTOR_TEST": "MOTOR",
}
