"""Encrypt the broker keys

Revision ID: 4d1f0a7c92be
Revises: b32d89e00d6c
Create Date: 2026-12-23

The keys were stored as they are; whoever got a copy of the database could trade on the
accounts. SECRET_KEY has to be set, as for the API itself.
"""

from collections.abc import Callable, Sequence

import sqlalchemy as sa

from alembic import op
from services.encryption import decrypt, encrypt

revision: str = "4d1f0a7c92be"
down_revision: str | None = "b32d89e00d6c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

brokers = sa.table(
    "user_brokers",
    sa.column("id", sa.Integer),
    sa.column("api_key", sa.String),
    sa.column("api_secret", sa.String),
)


def _change_keys(change: Callable[[str], str]) -> None:
    connection = op.get_bind()
    for row in connection.execute(sa.select(brokers)).all():
        connection.execute(
            brokers.update()
            .where(brokers.c.id == row.id)
            .values(api_key=change(row.api_key), api_secret=change(row.api_secret))
        )


def upgrade() -> None:
    # What decrypts is encrypted already: a run that stopped halfway can be repeated.
    _change_keys(lambda text: text if decrypt(text) is not None else encrypt(text))
    if op.get_bind().dialect.name == "postgresql":
        # An update leaves the old rows, with the plain keys, in the file of the table.
        with op.get_context().autocommit_block():
            op.execute("VACUUM FULL user_brokers")


def downgrade() -> None:
    _change_keys(lambda token: decrypt(token) or token)
