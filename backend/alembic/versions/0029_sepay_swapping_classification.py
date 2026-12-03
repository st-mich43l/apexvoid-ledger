"""Allow SePay activity to be classified as Swapping.

Revision ID: 0029
Revises: 0028
"""
from alembic import op
import sqlalchemy as sa

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
  op.drop_constraint(
    "ck_sepay_activity_classification", "SePayBankActivity", type_="check"
  )
  op.create_check_constraint(
    "ck_sepay_activity_classification",
    "SePayBankActivity",
    '"classification" IN ('
    "'unreviewed', 'income', 'expense', 'internal_transfer', 'swapping', "
    "'loan_repayment', 'loan_interest', 'savings_transfer'"
    ")",
  )


def downgrade() -> None:
  connection = op.get_bind()
  connection.execute(
    sa.text(
      'UPDATE "SePayBankActivity" SET "classification" = \'internal_transfer\' '
      'WHERE "classification" = \'swapping\''
    )
  )
  op.drop_constraint(
    "ck_sepay_activity_classification", "SePayBankActivity", type_="check"
  )
  op.create_check_constraint(
    "ck_sepay_activity_classification",
    "SePayBankActivity",
    '"classification" IN ('
    "'unreviewed', 'income', 'expense', 'internal_transfer', "
    "'loan_repayment', 'loan_interest', 'savings_transfer'"
    ")",
  )
