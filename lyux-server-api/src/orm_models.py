"""SQLAlchemy models for persistent LyuX API state."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

try:
    from .database import Base
except ImportError:
    from database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Setup(Base):
    __tablename__ = "setups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    configured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    school_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    uai_code: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    academy: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    school_year: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    domain: Mapped[str] = mapped_column(String(255), default="lyux.lan", nullable=False)
    admin_email: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    server_ip: Mapped[str] = mapped_column(String(45), default="", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Paris", nullable=False)
    network: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    modules: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    enrollment_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_update: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    update_window: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    default_profiles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    role: Mapped[str] = mapped_column(String(64), default="eleve", nullable=False)
    roles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    classe: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    subgroup: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    groups: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    room: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    is_supreme: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    tickets: Mapped[list["Ticket"]] = relationship(back_populates="user")


class Machine(Base):
    __tablename__ = "machines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hostname: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    client_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    mac_address: Mapped[str | None] = mapped_column(String(17), nullable=True)
    serial_number: Mapped[str | None] = mapped_column(String(128), nullable=True)
    building_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    room_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    profile_id: Mapped[str] = mapped_column(String(128), default="standard", nullable=False)
    role: Mapped[str] = mapped_column(String(64), default="eleve", nullable=False)
    ip_address: Mapped[str] = mapped_column(String(45), default="", nullable=False)
    logged_in_user: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="offline", nullable=False)
    locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cpu_info: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ram_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_teacher_pc: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    enrolled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    tickets: Mapped[list["Ticket"]] = relationship(back_populates="machine")


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hostname: Mapped[str] = mapped_column(
        ForeignKey("machines.hostname", ondelete="RESTRICT"), index=True, nullable=False
    )
    username: Mapped[str] = mapped_column(
        ForeignKey("users.username", ondelete="RESTRICT"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="new", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user: Mapped[User] = relationship(back_populates="tickets")
    machine: Mapped[Machine] = relationship(back_populates="tickets")


class OtpCode(Base):
    __tablename__ = "otp_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    room_id: Mapped[str] = mapped_column(String(128), nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    action: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(128), default="", nullable=False, index=True)
    target: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ip_address: Mapped[str] = mapped_column(String(45), default="", nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)


class ActiveSession(Base):
    __tablename__ = "active_sessions"
    __table_args__ = (UniqueConstraint("username", "hostname", name="uq_active_session_user_host"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(
        ForeignKey("users.username", ondelete="CASCADE"), index=True, nullable=False
    )
    hostname: Mapped[str] = mapped_column(String(255), nullable=False)
    ip_address: Mapped[str] = mapped_column(String(45), default="", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class SessionSync(Base):
    __tablename__ = "session_sync"

    username: Mapped[str] = mapped_column(
        ForeignKey("users.username", ondelete="CASCADE"), primary_key=True
    )
    last_machine: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    files_synced: Mapped[int] = mapped_column(Integer, default=0, nullable=False)