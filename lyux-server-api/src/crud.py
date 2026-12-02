"""Transaction-scoped CRUD helpers for the LyuX API."""

import secrets
import string
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from sqlalchemy import select, update
from sqlalchemy.orm import Session

try:
    from .orm_models import ActiveSession, AuditLog, Machine, OtpCode, SessionSync, Setup, Ticket, User
except ImportError:
    from orm_models import ActiveSession, AuditLog, Machine, OtpCode, SessionSync, Setup, Ticket, User


def _column_values(model: type, data: Mapping[str, Any], *, immutable: set[str] | None = None) -> dict[str, Any]:
    values = dict(data)
    allowed = {column.key for column in model.__table__.columns}
    invalid = set(values) - allowed
    if invalid:
        raise ValueError(f"Champs inconnus pour {model.__name__}: {', '.join(sorted(invalid))}")
    forbidden = set(values) & (immutable or set())
    if forbidden:
        raise ValueError(f"Champs non modifiables pour {model.__name__}: {', '.join(sorted(forbidden))}")
    return values


def get_user(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))


def create_user(db: Session, data: Mapping[str, Any]) -> User:
    user = User(**_column_values(User, data))
    db.add(user)
    db.flush()
    return user


def update_user(db: Session, username: str, data: Mapping[str, Any]) -> User | None:
    user = get_user(db, username)
    if user is None:
        return None
    values = _column_values(User, data, immutable={"id", "username", "created_at"})
    for key, value in values.items():
        setattr(user, key, value)
    db.flush()
    return user


def delete_user(db: Session, username: str) -> bool:
    user = get_user(db, username)
    if user is None:
        return False
    db.delete(user)
    db.flush()
    return True


def get_all_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.username)))


def get_setup(db: Session) -> Setup | None:
    return db.get(Setup, 1)


def upsert_setup(db: Session, data: Mapping[str, Any]) -> Setup:
    values = _column_values(Setup, data, immutable={"id"})
    setup = get_setup(db)
    if setup is None:
        setup = Setup(id=1, **values)
        db.add(setup)
    else:
        for key, value in values.items():
            setattr(setup, key, value)
    db.flush()
    return setup


def get_machine(db: Session, hostname: str) -> Machine | None:
    return db.scalar(select(Machine).where(Machine.hostname == hostname))


def find_machine_by_identity(
    db: Session,
    *,
    client_id: str | None = None,
    mac_address: str | None = None,
) -> Machine | None:
    conditions = []
    if client_id:
        conditions.append(Machine.client_id == client_id)
    if mac_address:
        conditions.append(Machine.mac_address == mac_address)
    if not conditions:
        return None
    from sqlalchemy import or_

    return db.scalar(select(Machine).where(or_(*conditions)))


def get_machines(
    db: Session,
    room_id: str | None = None,
    building_id: str | None = None,
) -> list[Machine]:
    query = select(Machine)
    if room_id is not None:
        query = query.where(Machine.room_id == room_id)
    if building_id is not None:
        query = query.where(Machine.building_id == building_id)
    return list(db.scalars(query.order_by(Machine.hostname)))


def enroll_machine(db: Session, data: Mapping[str, Any]) -> Machine:
    machine = Machine(**_column_values(Machine, data))
    db.add(machine)
    db.flush()
    return machine


def update_machine(db: Session, hostname: str, data: Mapping[str, Any]) -> Machine | None:
    machine = get_machine(db, hostname)
    if machine is None:
        return None
    values = _column_values(
        Machine,
        data,
        immutable={"id", "hostname", "client_id", "enrolled_at"},
    )
    for key, value in values.items():
        setattr(machine, key, value)
    db.flush()
    return machine


def delete_machine(db: Session, hostname: str) -> bool:
    machine = get_machine(db, hostname)
    if machine is None:
        return False
    db.delete(machine)
    db.flush()
    return True


def update_machine_last_seen(db: Session, hostname: str) -> Machine | None:
    machine = db.scalar(select(Machine).where(Machine.hostname == hostname))
    if machine is None:
        return None
    machine.last_seen = datetime.now(timezone.utc)
    db.flush()
    return machine


def create_ticket(db: Session, data: Mapping[str, Any]) -> Ticket:
    ticket = Ticket(**_column_values(Ticket, data))
    db.add(ticket)
    db.flush()
    return ticket


def get_tickets(db: Session, status: str | None = None) -> list[Ticket]:
    query = select(Ticket)
    if status is not None:
        query = query.where(Ticket.status == status)
    return list(db.scalars(query.order_by(Ticket.created_at.desc(), Ticket.id.desc())))


def create_otp(
    db: Session,
    room_id: str,
    created_by: str,
    validity_minutes: int = 30,
) -> OtpCode:
    if validity_minutes <= 0:
        raise ValueError("La durée de validité OTP doit être positive.")

    alphabet = string.ascii_uppercase + string.digits
    for _attempt in range(10):
        code = f"LYUX-{''.join(secrets.choice(alphabet) for _ in range(6))}"
        if db.scalar(select(OtpCode.id).where(OtpCode.code == code)) is None:
            break
    else:
        raise RuntimeError("Impossible de générer un code OTP unique.")

    now = datetime.now(timezone.utc)
    otp = OtpCode(
        code=code,
        room_id=room_id,
        created_by=created_by,
        created_at=now,
        expires_at=now + timedelta(minutes=validity_minutes),
    )
    db.add(otp)
    db.flush()
    return otp


def get_otp(db: Session, code: str) -> OtpCode | None:
    return db.scalar(select(OtpCode).where(OtpCode.code == code))


def validate_otp(db: Session, code: str, room_id: str) -> bool:
    """Atomically consume a matching, unused, unexpired OTP in the caller's transaction."""
    now = datetime.now(timezone.utc)
    result = db.execute(
        update(OtpCode)
        .where(
            OtpCode.code == code,
            OtpCode.room_id == room_id,
            OtpCode.used.is_(False),
            OtpCode.expires_at > now,
        )
        .values(used=True, used_at=now)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def log_action(
    db: Session,
    action: str,
    actor: str,
    target: str,
    detail: str,
    ip: str,
) -> AuditLog:
    entry = AuditLog(
        action=action,
        actor=actor,
        target=target,
        detail=detail,
        ip_address=ip,
    )
    db.add(entry)
    db.flush()
    return entry


def get_active_sessions(db: Session, username: str) -> list[ActiveSession]:
    return list(
        db.scalars(
            select(ActiveSession)
            .where(ActiveSession.username == username)
            .order_by(ActiveSession.started_at)
        )
    )


def get_all_active_sessions(db: Session) -> list[ActiveSession]:
    return list(db.scalars(select(ActiveSession).order_by(ActiveSession.username, ActiveSession.started_at)))


def upsert_active_session(db: Session, username: str, hostname: str, ip_address: str = "") -> ActiveSession:
    now = datetime.now(timezone.utc)
    session = db.scalar(
        select(ActiveSession).where(
            ActiveSession.username == username,
            ActiveSession.hostname == hostname,
        )
    )
    if session is None:
        session = ActiveSession(
            username=username,
            hostname=hostname,
            ip_address=ip_address,
            started_at=now,
            last_seen=now,
        )
        db.add(session)
    else:
        session.ip_address = ip_address
        session.started_at = now
        session.last_seen = now
    db.flush()
    return session


def delete_active_session(db: Session, username: str, hostname: str) -> bool:
    session = db.scalar(
        select(ActiveSession).where(
            ActiveSession.username == username,
            ActiveSession.hostname == hostname,
        )
    )
    if session is None:
        return False
    db.delete(session)
    db.flush()
    return True


def get_session_sync(db: Session, username: str) -> SessionSync | None:
    return db.get(SessionSync, username)


def get_all_session_sync(db: Session) -> list[SessionSync]:
    return list(db.scalars(select(SessionSync).order_by(SessionSync.username)))


def upsert_session_sync(
    db: Session,
    username: str,
    hostname: str,
    files_synced: int = 0,
) -> SessionSync:
    state = get_session_sync(db, username)
    if state is None:
        state = SessionSync(username=username)
        db.add(state)
    state.last_machine = hostname
    state.last_sync_at = datetime.now(timezone.utc)
    state.files_synced = max(0, int(files_synced))
    db.flush()
    return state