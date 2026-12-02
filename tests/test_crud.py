import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool


API_SRC = Path(__file__).resolve().parents[1] / "lyux-server-api" / "src"
sys.path.insert(0, str(API_SRC))

import crud
from database import Base
from orm_models import Machine, Setup, Ticket, User


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
        session.rollback()
    engine.dispose()


def test_user_crud_and_reject_plaintext_password(db):
    user = crud.create_user(
        db,
        {"username": "alice", "role": "prof", "roles": ["prof"], "password_hash": "hashed"},
    )
    db.commit()

    assert crud.get_user(db, "alice").id == user.id
    assert crud.get_all_users(db) == [user]
    assert crud.update_user(db, "alice", {"display_name": "Alice"}).display_name == "Alice"
    assert crud.update_user(db, "missing", {"display_name": "Unknown"}) is None
    assert crud.delete_user(db, "alice") is True
    assert crud.delete_user(db, "alice") is False

    with pytest.raises(ValueError, match="Champs inconnus"):
        crud.create_user(db, {"username": "plain", "password": "not-allowed"})


def test_setup_upsert_keeps_nested_values(db):
    created = crud.upsert_setup(
        db,
        {"school_name": "LyuX", "network": {"server_ip": "10.0.0.1"}, "default_profiles": ["standard"]},
    )
    updated = crud.upsert_setup(db, {"school_name": "LyuX test", "modules": {"veyon": True}})

    assert created.id == updated.id == 1
    assert crud.get_setup(db).school_name == "LyuX test"
    assert crud.get_setup(db).network == {"server_ip": "10.0.0.1"}


def test_machine_crud_and_ticket_foreign_keys(db):
    crud.create_user(db, {"username": "alice", "role": "prof"})
    machine = crud.enroll_machine(db, {"hostname": "pc-01", "room_id": "C14"})
    db.commit()

    assert crud.get_machines(db, "C14")[0].hostname == machine.hostname
    assert crud.update_machine_last_seen(db, "pc-01").last_seen is not None
    assert crud.update_machine_last_seen(db, "missing") is None

    ticket = crud.create_ticket(
        db,
        {
            "ticket_id": "TEST-1",
            "title": "Écran",
            "category": "hardware",
            "hostname": "pc-01",
            "username": "alice",
        },
    )
    db.commit()
    assert crud.get_tickets(db, ticket.status)[0].ticket_id == "TEST-1"

    with pytest.raises(IntegrityError):
        crud.create_ticket(
            db,
            {
                "ticket_id": "TEST-2",
                "title": "Référence invalide",
                "category": "hardware",
                "hostname": "unknown-pc",
                "username": "unknown-user",
            },
        )
    db.rollback()


def test_otp_is_room_scoped_and_single_use(db):
    otp = crud.create_otp(db, "C14", "admin", validity_minutes=5)

    assert crud.validate_otp(db, otp.code, "C12") is False
    assert crud.validate_otp(db, otp.code, "C14") is True
    assert crud.validate_otp(db, otp.code, "C14") is False


def test_audit_log_creation(db):
    entry = crud.log_action(db, "profile.apply", "admin", "pc-01", "applied", "127.0.0.1")

    assert entry.id is not None
    assert entry.action == "profile.apply"
    assert entry.actor == "admin"