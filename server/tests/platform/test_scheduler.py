from __future__ import annotations

import pytest
from sqlalchemy import create_engine

import scheduler


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.delenv("ENABLE_SCHEDULER", raising=False)
    scheduler.stop_strategy_scheduler()
    yield
    scheduler.stop_strategy_scheduler()


@pytest.fixture
def sqlite_engine():
    return create_engine("sqlite://")


def test_scheduler_starts_once_per_process(sqlite_engine):
    assert scheduler.start_strategy_scheduler(sqlite_engine) is True
    assert scheduler.start_strategy_scheduler(sqlite_engine) is False


def test_scheduler_can_be_restarted_after_stop(sqlite_engine):
    assert scheduler.start_strategy_scheduler(sqlite_engine) is True
    scheduler.stop_strategy_scheduler()
    assert scheduler.start_strategy_scheduler(sqlite_engine) is True


@pytest.mark.parametrize("value", ["0", "false", "OFF", " no "])
def test_scheduler_can_be_disabled(monkeypatch, sqlite_engine, value):
    monkeypatch.setenv("ENABLE_SCHEDULER", value)
    assert scheduler.start_strategy_scheduler(sqlite_engine) is False


class FakeResult:
    def __init__(self, value: bool) -> None:
        self._value = value

    def scalar(self) -> bool:
        return self._value


class FakeConnection:
    def __init__(self, lock_free: bool) -> None:
        self.lock_free = lock_free
        self.closed = False
        self.options: dict = {}

    def execution_options(self, **options):
        self.options.update(options)
        return self

    def execute(self, statement, params):
        assert "pg_try_advisory_lock" in str(statement)
        assert params == {"key": scheduler.ADVISORY_LOCK_KEY}
        return FakeResult(self.lock_free)

    def close(self) -> None:
        self.closed = True


class FakeDialect:
    name = "postgresql"


class FakePostgresEngine:
    dialect = FakeDialect()

    def __init__(self, lock_free: bool) -> None:
        self.connection = FakeConnection(lock_free)

    def connect(self) -> FakeConnection:
        return self.connection


def test_second_process_does_not_start_a_scheduler():
    engine = FakePostgresEngine(lock_free=False)
    assert scheduler.start_strategy_scheduler(engine) is False
    assert engine.connection.closed


def test_lock_is_held_in_autocommit_and_released_on_stop():
    engine = FakePostgresEngine(lock_free=True)
    assert scheduler.start_strategy_scheduler(engine) is True
    assert engine.connection.options == {"isolation_level": "AUTOCOMMIT"}
    assert not engine.connection.closed

    scheduler.stop_strategy_scheduler()
    assert engine.connection.closed
