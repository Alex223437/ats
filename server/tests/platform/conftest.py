from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# database.py creates the PostgreSQL engine and the routes load these on import; the light
# CI jobs do without them, the job with the packages of the Docker image has them all.
PLATFORM_PACKAGES = ("psycopg2", "fastapi", "jose", "passlib", "email_validator")


@pytest.fixture
def make_session(tmp_path):
    """Sessions on one SQLite file with the tables of the platform."""
    for package in PLATFORM_PACKAGES:
        pytest.importorskip(package)
    import models  # noqa: F401  registers every table
    from database import Base

    engine = create_engine(f"sqlite:///{tmp_path / 'platform.db'}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


@pytest.fixture
def db(make_session):
    with make_session() as session:
        yield session
