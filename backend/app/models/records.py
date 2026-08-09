from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class TelemetrySampleORM(Base):
    __tablename__ = "telemetry_samples"
    __table_args__ = (UniqueConstraint("vehicle_id", "boot_id", "sequence"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(Integer, index=True)
    boot_id: Mapped[int] = mapped_column(Integer, index=True)
    sequence: Mapped[int] = mapped_column(Integer, index=True)
    time_boot_ms: Mapped[int] = mapped_column(Integer)
    mission_id: Mapped[str] = mapped_column(String(80), index=True)
    base_rx_timestamp: Mapped[datetime] = mapped_column(DateTime)
    received_via_rf: Mapped[bool] = mapped_column(Boolean, default=False)
    received_via_mqtt: Mapped[bool] = mapped_column(Boolean, default=False)
    flight_state: Mapped[str] = mapped_column(String(40))
    latitude_deg: Mapped[float] = mapped_column(Float)
    longitude_deg: Mapped[float] = mapped_column(Float)
    estimated_altitude_m: Mapped[float] = mapped_column(Float)
    roll_deg: Mapped[float] = mapped_column(Float)
    pitch_deg: Mapped[float] = mapped_column(Float)
    yaw_deg: Mapped[float] = mapped_column(Float)
    payload: Mapped[dict] = mapped_column(JSON)


class EventORM(Base):
    __tablename__ = "events"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, index=True)
    severity: Mapped[str] = mapped_column(String(20), index=True)
    source: Mapped[str] = mapped_column(String(40), index=True)
    type: Mapped[str] = mapped_column(String(80), index=True)
    description: Mapped[str] = mapped_column(Text)


class CommandORM(Base):
    __tablename__ = "commands"

    command_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    issued_at_utc: Mapped[datetime] = mapped_column(DateTime, index=True)
    vehicle_id: Mapped[int] = mapped_column(Integer)
    boot_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    command_type: Mapped[str] = mapped_column(String(60), index=True)
    status: Mapped[str] = mapped_column(String(40), index=True)
    transport: Mapped[str] = mapped_column(String(20))
    payload: Mapped[dict] = mapped_column(JSON)


class ImageORM(Base):
    __tablename__ = "images"

    image_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    capture_sequence: Mapped[int] = mapped_column(Integer, index=True)
    capture_utc: Mapped[datetime] = mapped_column(DateTime)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    altitude: Mapped[float] = mapped_column(Float)
    mining_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    mining_score: Mapped[float] = mapped_column(Float, default=0)
    thumbnail_url: Mapped[str] = mapped_column(Text)
    preview_url: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSON)
