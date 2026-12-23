"""Broker keys: encrypted in the database, plain in the application."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import text

MIGRATIONS = Path(__file__).parents[2] / "alembic" / "versions"


def stored(session):
    return session.execute(text("select api_key, api_secret from user_brokers")).one()


def add_broker(session):
    from models import UserBroker

    broker = UserBroker(user_id=1, broker="alpaca", api_key="PK-TEST", api_secret="secret")
    session.add(broker)
    session.commit()
    return broker.id


def test_the_database_holds_no_plain_keys(make_session):
    from models import UserBroker

    with make_session() as session:
        key = add_broker(session)
        for value in stored(session):
            assert "PK-TEST" not in value and "secret" not in value
    with make_session() as session:
        broker = session.get(UserBroker, key)
        assert (broker.api_key, broker.api_secret) == ("PK-TEST", "secret")


def test_the_same_key_never_looks_the_same(make_session):
    from services.encryption import decrypt, encrypt

    first, second = encrypt("PK-TEST"), encrypt("PK-TEST")
    assert first != second
    assert decrypt(first) == decrypt(second) == "PK-TEST"
    assert decrypt(first[:-2] + "AA") is None  # changed on the way


def test_with_another_secret_key_the_keys_are_unreadable_not_wrong(make_session, monkeypatch):
    import settings
    from models import UserBroker
    from services.alpaca import BrokerError, account_of

    with make_session() as session:
        key = add_broker(session)
    monkeypatch.setattr(settings, "SECRET_KEY", "another secret key of the same length, 48 chars.")
    with make_session() as session:
        broker = session.get(UserBroker, key)
        assert broker.api_key is None
        with pytest.raises(BrokerError, match="connect Alpaca again"):
            account_of(broker)


def test_the_migration_encrypts_what_is_there_and_can_run_twice(db):
    pytest.importorskip("alembic.migration")
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    path = next(MIGRATIONS.glob("4d1f0a7c92be_*.py"))
    spec = importlib.util.spec_from_file_location("encrypt_broker_keys", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    db.execute(
        text(
            "insert into user_brokers (user_id, broker, api_key, api_secret)"
            " values (1, 'alpaca', 'PK-OLD', 'old secret')"
        )
    )
    with Operations.context(MigrationContext.configure(db.connection())):
        from models import UserBroker

        migration.upgrade()
        encrypted = stored(db)
        assert "PK-OLD" not in encrypted[0]
        assert db.query(UserBroker.api_key, UserBroker.api_secret).one() == ("PK-OLD", "old secret")

        migration.upgrade()
        assert stored(db) == encrypted

        migration.downgrade()
        assert stored(db) == ("PK-OLD", "old secret")
