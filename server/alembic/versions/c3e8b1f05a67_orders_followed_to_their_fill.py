"""Orders of the strategies followed to their fill

Revision ID: c3e8b1f05a67
Revises: 7a90c5e3d148
Create Date: 2026-12-23

``trade_logs`` becomes a list of orders with their state at the broker. Before, a row was
"matched" as soon as the order was sent, quantities were cut to whole numbers, dollars were
stored as shares, and strategies that only notify logged trades that never happened.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c3e8b1f05a67"
down_revision: str | None = "7a90c5e3d148"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "strategy_tickers", sa.Column("target", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column(
        "strategies",
        sa.Column("allow_short", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("strategies", sa.Column("last_error", sa.String(), nullable=True))
    # Every type but "market" was refused by the broker: the price it needs was never asked for.
    op.drop_column("strategies", "order_type")
    # Networks were stored inside the container and went with it at every deployment.
    op.execute("UPDATE strategies SET last_trained_at = NULL")

    op.alter_column("trade_logs", "quantity", existing_type=sa.Integer(), type_=sa.Float())
    op.add_column(
        "trade_logs",
        sa.Column("reason", sa.String(), nullable=False, server_default="signal"),
    )
    op.add_column(
        "trade_logs",
        sa.Column("filled_quantity", sa.Float(), nullable=False, server_default="0"),
    )
    op.add_column("trade_logs", sa.Column("filled_at", sa.DateTime(), nullable=True))
    op.add_column("trade_logs", sa.Column("client_order_id", sa.String(), nullable=True))
    op.create_unique_constraint("trade_logs_client_order_id_key", "trade_logs", ["client_order_id"])
    op.add_column("trade_logs", sa.Column("signal_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "trade_logs_signal_id_fkey",
        "trade_logs",
        "signal_logs",
        ["signal_id"],
        ["id"],
        ondelete="SET NULL",
    )
    # What never went to the broker is no trade; what did is asked for at the next check.
    op.execute("DELETE FROM trade_logs WHERE broker_order_id IS NULL")
    op.execute("UPDATE trade_logs SET status = 'accepted', pnl = NULL")
    op.drop_column("trade_logs", "exit_price")
    op.drop_column("trade_logs", "exit_time")
    op.drop_column("trade_logs", "is_order")


def downgrade() -> None:
    op.add_column(
        "trade_logs", sa.Column("is_order", sa.Boolean(), nullable=True, server_default=sa.true())
    )
    op.add_column("trade_logs", sa.Column("exit_time", sa.DateTime(), nullable=True))
    op.add_column("trade_logs", sa.Column("exit_price", sa.Float(), nullable=True))
    op.drop_constraint("trade_logs_signal_id_fkey", "trade_logs", type_="foreignkey")
    op.drop_column("trade_logs", "signal_id")
    op.drop_constraint("trade_logs_client_order_id_key", "trade_logs", type_="unique")
    op.drop_column("trade_logs", "client_order_id")
    op.drop_column("trade_logs", "filled_at")
    op.drop_column("trade_logs", "filled_quantity")
    op.drop_column("trade_logs", "reason")
    op.alter_column("trade_logs", "quantity", existing_type=sa.Float(), type_=sa.Integer())
    op.add_column(
        "strategies", sa.Column("order_type", sa.String(), nullable=True, server_default="market")
    )
    op.drop_column("strategies", "last_error")
    op.drop_column("strategies", "allow_short")
    op.drop_column("strategy_tickers", "target")
