"""Remove the links of strategies to tickers that are gone

Revision ID: 7a90c5e3d148
Revises: 4d1f0a7c92be
Create Date: 2026-12-23

Removing a ticker from the watchlist left its links with an empty ticker; the automation
stopped on the first one and did not get to the strategies after it.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "7a90c5e3d148"
down_revision: str | None = "4d1f0a7c92be"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    links = sa.table("strategy_tickers", sa.column("strategy_id"), sa.column("user_stock_id"))
    op.execute(
        links.delete().where(links.c.user_stock_id.is_(None) | links.c.strategy_id.is_(None))
    )


def downgrade() -> None:
    pass  # nothing to bring back
