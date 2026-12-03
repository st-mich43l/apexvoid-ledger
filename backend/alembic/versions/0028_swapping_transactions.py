"""Add non-cash-flow swapping transactions.

Revision ID: 0028
Revises: 0027
"""
from alembic import op
import sqlalchemy as sa

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
  op.drop_constraint("ck_transaction_type", "Transaction", type_="check")
  op.create_check_constraint(
    "ck_transaction_type",
    "Transaction",
    '"transactionType" IN (\'income\', \'expense\', \'swapping\')',
  )
  op.alter_column(
    "Transaction",
    "categoryId",
    existing_type=sa.String(),
    nullable=True,
  )


def downgrade() -> None:
  connection = op.get_bind()
  has_swaps = connection.execute(
    sa.text('SELECT 1 FROM "Transaction" WHERE "transactionType" = \'swapping\' LIMIT 1')
  ).first()
  if has_swaps:
    raise RuntimeError(
      "Cannot downgrade while Swapping transactions exist; converting them would affect Cash Flow."
    )
  op.alter_column(
    "Transaction",
    "categoryId",
    existing_type=sa.String(),
    nullable=False,
  )
  op.drop_constraint("ck_transaction_type", "Transaction", type_="check")
  op.create_check_constraint(
    "ck_transaction_type",
    "Transaction",
    '"transactionType" IN (\'income\', \'expense\')',
  )
