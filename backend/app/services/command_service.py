from __future__ import annotations

from app.schemas.commands import CRITICAL_COMMANDS, CommandCreate, CommandRecord
from app.services.mission_logger import MissionLogger


class CommandService:
    def __init__(self, logger: MissionLogger) -> None:
        self.logger = logger
        self.commands: list[CommandRecord] = []

    def issue(self, payload: CommandCreate) -> CommandRecord:
        expected = CRITICAL_COMMANDS.get(payload.command_type)
        if expected and payload.confirmation_token != expected:
            command = CommandRecord(**payload.model_dump(), status="REJECTED", ack_message=f"Requiere confirmar: {expected}")
            self.commands.append(command)
            self.logger.log("COMMAND_REJECTED", f"{payload.command_type} rechazado por confirmacion invalida", "WARNING", "COMMAND")
            return command

        command = CommandRecord(**payload.model_dump(), status="SENT")
        self.commands.append(command)
        self.logger.log("COMMAND_SENT", f"Comando {command.command_type} enviado por {command.transport}", "INFO", "COMMAND")
        command.status = "ACCEPTED"
        command.ack_message = "ACK simulado: recibido por transporte abstracto"
        return command

    def list(self) -> list[CommandRecord]:
        return self.commands[-100:]
