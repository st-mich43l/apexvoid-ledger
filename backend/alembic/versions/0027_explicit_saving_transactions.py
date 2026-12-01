"""Track Saving Pot contributions from explicit Saving transactions only.

Revision ID: 0027
Revises: 0026
"""
from alembic import op
import sqlalchemy as sa

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
  op.add_column(
    "SavingPotEntry",
    sa.Column("sourceTransactionId", sa.String(length=36), nullable=True),
  )
  op.drop_constraint("ck_saving_pot_entry_type", "SavingPotEntry", type_="check")
  op.create_check_constraint(
    "ck_saving_pot_entry_type",
    "SavingPotEntry",
    '"entryType" IN ('
    "'opening', 'manual_add', 'manual_subtract', 'balance_correction', "
    "'month_apply', 'month_reconciliation', 'legacy_baseline', 'saving_transaction'"
    ")",
  )
  op.create_index(
    "ix_saving_pot_entry_source_transaction",
    "SavingPotEntry",
    ["savingPotId", "sourceTransactionId"],
  )


def downgrade() -> None:
  op.drop_index("ix_saving_pot_entry_source_transaction", table_name="SavingPotEntry")
  op.drop_constraint("ck_saving_pot_entry_type", "SavingPotEntry", type_="check")
  op.create_check_constraint(
    "ck_saving_pot_entry_type",
    "SavingPotEntry",
    '"entryType" IN ('
    "'opening', 'manual_add', 'manual_subtract', 'balance_correction', "
    "'month_apply', 'month_reconciliation', 'legacy_baseline'"
    ")",
  )
  op.drop_column("SavingPotEntry", "sourceTransactionId")
