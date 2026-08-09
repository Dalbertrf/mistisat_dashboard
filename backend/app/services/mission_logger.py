from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from app.schemas.telemetry import EventRecord


class MissionLogger:
    def __init__(self) -> None:
        self.events: list[EventRecord] = []

    def log(self, type_: str, description: str, severity: str = "INFO", source: str = "BASE") -> EventRecord:
        event = EventRecord(
            id=str(uuid4()),
            timestamp=datetime.now(timezone.utc),
            severity=severity,  # type: ignore[arg-type]
            source=source,
            type=type_,
            description=description,
        )
        self.events.append(event)
        self.events = self.events[-500:]
        return event

    def recent(self, limit: int = 100) -> list[EventRecord]:
        return self.events[-limit:]
