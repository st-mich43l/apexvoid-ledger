import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
  Boolean,
  CheckConstraint,
  DateTime,
  ForeignKey,
  Index,
  JSON,
  Integer,
  Numeric,
  String,
  UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class User(Base):
  __tablename__ = "User"

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  username: Mapped[str] = mapped_column("username", String, nullable=False, unique=True)
  hashed_password: Mapped[str] = mapped_column("hashedPassword", String, nullable=False)
  is_admin: Mapped[bool] = mapped_column("isAdmin", Boolean, nullable=False, default=False)
  must_change_password: Mapped[bool] = mapped_column(
    "mustChangePassword", Boolean, nullable=False, default=False
  )
  # NULL until they pick one on first login (see routers/auth.py's PATCH /currency).
  preferred_currency: Mapped[str | None] = mapped_column("preferredCurrency", String, nullable=True)
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  updated_at: Mapped[datetime] = mapped_column(
    "updatedAt",
    DateTime,
    nullable=False,
    default=lambda: datetime.now(timezone.utc),
    onupdate=lambda: datetime.now(timezone.utc),
  )


class FinancialAccount(Base):
  """A user-owned external account balance, without transaction ingestion."""

  __tablename__ = "FinancialAccount"
  __table_args__ = (
    UniqueConstraint(
      "userId",
      "provider",
      "externalAccountId",
      name="uq_financial_account_user_provider_external",
    ),
    CheckConstraint(
      "currency IN ('USD', 'EUR', 'GBP', 'AUD', 'JPY', 'CNY', 'VND')",
      name="ck_financial_account_currency",
    ),
    CheckConstraint(
      '"balanceStatus" IN (\'verified\', \'stale\', \'unavailable\', \'inactive\')',
      name="ck_financial_account_balance_status",
    ),
    Index("ix_financial_account_user_id", "userId"),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  user_id: Mapped[str] = mapped_column(
    "userId", ForeignKey("User.id", ondelete="CASCADE"), nullable=False
  )
  provider: Mapped[str] = mapped_column(String(32), nullable=False)
  external_account_id: Mapped[str] = mapped_column("externalAccountId", String(128), nullable=False)
  # Fernet-encrypted SePay API token. Never expose this through a response schema.
  credential_ciphertext: Mapped[str | None] = mapped_column(
    "credentialCiphertext", String(2048), nullable=True
  )
  # Optional Fernet-encrypted API key configured for this account's SePay
  # webhook. It is intentionally distinct from the SePay API token.
  webhook_auth_ciphertext: Mapped[str | None] = mapped_column(
    "webhookAuthCiphertext", String(2048), nullable=True
  )
  webhook_auth_type: Mapped[str | None] = mapped_column(
    "webhookAuthType", String(24), nullable=True
  )
  webhook_auth_client_id_ciphertext: Mapped[str | None] = mapped_column(
    "webhookAuthClientIdCiphertext", String(2048), nullable=True
  )
  bank_name: Mapped[str] = mapped_column("bankName", String(100), nullable=False)
  account_number_masked: Mapped[str] = mapped_column(
    "accountNumberMasked", String(32), nullable=False
  )
  account_name: Mapped[str | None] = mapped_column("accountName", String(160), nullable=True)
  currency: Mapped[str] = mapped_column(String(3), nullable=False)
  balance: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
  balance_status: Mapped[str] = mapped_column(
    "balanceStatus", String(16), nullable=False, default="unavailable"
  )
  last_synced_at: Mapped[datetime | None] = mapped_column(
    "lastSyncedAt", DateTime(timezone=True), nullable=True
  )
  last_transaction_at: Mapped[datetime | None] = mapped_column(
    "lastTransactionAt", DateTime(timezone=True), nullable=True
  )
  last_sync_attempt_at: Mapped[datetime | None] = mapped_column(
    "lastSyncAttemptAt", DateTime(timezone=True), nullable=True
  )
  last_sync_error: Mapped[str | None] = mapped_column(
    "lastSyncError", String(160), nullable=True
  )
  account_number_fingerprint: Mapped[str | None] = mapped_column(
    "accountNumberFingerprint", String(64), nullable=True
  )
  # Optional outgoing-transaction categorization rule for this connected
  # account. A rule must include at least one textual matcher; amount alone is
  # intentionally never sufficient for automatic classification.
  auto_category_id: Mapped[str | None] = mapped_column(
    "autoCategoryId", ForeignKey("Category.id", ondelete="SET NULL"), nullable=True
  )
  auto_description_contains: Mapped[str | None] = mapped_column(
    "autoDescriptionContains", String(160), nullable=True
  )
  auto_reference_contains: Mapped[str | None] = mapped_column(
    "autoReferenceContains", String(160), nullable=True
  )
  auto_rule_enabled: Mapped[bool] = mapped_column(
    "autoRuleEnabled", Boolean, nullable=False, default=False
  )
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  updated_at: Mapped[datetime] = mapped_column(
    "updatedAt",
    DateTime(timezone=True),
    nullable=False,
    default=lambda: datetime.now(timezone.utc),
    onupdate=lambda: datetime.now(timezone.utc),
  )

  @property
  def webhook_auth_enabled(self) -> bool:
    """Expose only whether account-scoped webhook authentication is configured."""
    return bool(self.webhook_auth_ciphertext)


class SePayBankActivity(Base):
  """Durable SePay webhook inbox and bank-activity record.

  The original payload is retained for audit, while account matching uses a
  keyed fingerprint and never depends on the visible account number's suffix.
  """

  __tablename__ = "SePayBankActivity"
  __table_args__ = (
    UniqueConstraint(
      "provider", "providerTransactionId", name="uq_sepay_activity_provider_transaction"
    ),
    CheckConstraint('"direction" IN (\'in\', \'out\')', name="ck_sepay_activity_direction"),
    CheckConstraint(
      '"processingStatus" IN (\'pending_review\', \'processed\', \'unmatched\', \'failed\')',
      name="ck_sepay_activity_processing_status",
    ),
    CheckConstraint(
      '"classification" IN (\'unreviewed\', \'income\', \'expense\', \'internal_transfer\', \'swapping\', \'loan_repayment\', \'loan_interest\', \'savings_transfer\')',
      name="ck_sepay_activity_classification",
    ),
    CheckConstraint("amount > 0", name="ck_sepay_activity_amount_positive"),
    CheckConstraint(
      '"currency" IN (\'USD\', \'EUR\', \'GBP\', \'AUD\', \'JPY\', \'CNY\', \'VND\')',
      name="ck_sepay_activity_currency",
    ),
    Index("ix_sepay_activity_user_occurred", "userId", "occurredAt"),
    Index("ix_sepay_activity_account_occurred", "financialAccountId", "occurredAt"),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  provider: Mapped[str] = mapped_column(String(32), nullable=False, default="sepay")
  provider_transaction_id: Mapped[str] = mapped_column(
    "providerTransactionId", String(128), nullable=False
  )
  user_id: Mapped[str | None] = mapped_column(
    "userId", ForeignKey("User.id", ondelete="SET NULL"), nullable=True
  )
  financial_account_id: Mapped[str | None] = mapped_column(
    "financialAccountId", ForeignKey("FinancialAccount.id", ondelete="SET NULL"), nullable=True
  )
  account_number_fingerprint: Mapped[str] = mapped_column(
    "accountNumberFingerprint", String(64), nullable=False
  )
  account_number_masked: Mapped[str] = mapped_column(
    "accountNumberMasked", String(32), nullable=False
  )
  occurred_at: Mapped[datetime] = mapped_column("occurredAt", DateTime(timezone=True), nullable=False)
  direction: Mapped[str] = mapped_column(String(8), nullable=False)
  amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
  currency: Mapped[str] = mapped_column(String(3), nullable=False, default="VND")
  description: Mapped[str | None] = mapped_column(String(500), nullable=True)
  bank_reference: Mapped[str | None] = mapped_column("bankReference", String(255), nullable=True)
  running_balance: Mapped[Decimal | None] = mapped_column(
    "runningBalance", Numeric(18, 2), nullable=True
  )
  processing_status: Mapped[str] = mapped_column(
    "processingStatus", String(20), nullable=False, default="pending_review"
  )
  classification: Mapped[str] = mapped_column(
    String(32), nullable=False, default="unreviewed"
  )
  linked_transaction_id: Mapped[str | None] = mapped_column(
    "linkedTransactionId", ForeignKey("Transaction.id", ondelete="SET NULL"), nullable=True
  )
  matched_kind: Mapped[str | None] = mapped_column("matchedKind", String(32), nullable=True)
  matched_id: Mapped[str | None] = mapped_column("matchedId", String(128), nullable=True)
  received_at: Mapped[datetime] = mapped_column(
    "receivedAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  processed_at: Mapped[datetime | None] = mapped_column(
    "processedAt", DateTime(timezone=True), nullable=True
  )
  processing_error: Mapped[str | None] = mapped_column(
    "processingError", String(240), nullable=True
  )
  original_payload: Mapped[dict] = mapped_column("originalPayload", JSON, nullable=False)


class Loan(Base):
  __tablename__ = "Loan"
  __table_args__ = (
    CheckConstraint(
      "currency IN ('USD', 'EUR', 'GBP', 'AUD', 'JPY', 'CNY', 'VND')",
      name="ck_loan_currency",
    ),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  user_id: Mapped[str] = mapped_column("userId", String, nullable=False)
  bank_name: Mapped[str] = mapped_column("bankName", String, nullable=False)
  open_date: Mapped[datetime] = mapped_column("openDate", DateTime, nullable=False)
  disbursement_amount: Mapped[float] = mapped_column("disbursementAmount", Numeric(14, 2), nullable=False)
  currency: Mapped[str] = mapped_column(String(3), nullable=False, default="VND")
  interest_rate_per_year: Mapped[float] = mapped_column("interestRatePerYear", Numeric(6, 3), nullable=False)
  duration_months: Mapped[int] = mapped_column("durationMonths", Integer, nullable=False, default=12)
  loan_type: Mapped[str] = mapped_column("loanType", String, nullable=False, default="unsecured")
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  updated_at: Mapped[datetime] = mapped_column(
    "updatedAt",
    DateTime,
    nullable=False,
    default=lambda: datetime.now(timezone.utc),
    onupdate=lambda: datetime.now(timezone.utc),
  )


class Category(Base):
  __tablename__ = "Category"
  __table_args__ = (
    UniqueConstraint("userId", "categoryType", "normalizedName", name="uq_category_user_type_name"),
    CheckConstraint('"categoryType" IN (\'income\', \'expense\')', name="ck_category_type"),
    Index("ix_category_user_id", "userId"),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  user_id: Mapped[str] = mapped_column(
    "userId", ForeignKey("User.id", ondelete="CASCADE"), nullable=False
  )
  name: Mapped[str] = mapped_column(String(80), nullable=False)
  normalized_name: Mapped[str] = mapped_column("normalizedName", String(80), nullable=False)
  category_type: Mapped[str] = mapped_column("categoryType", String(16), nullable=False)
  icon: Mapped[str | None] = mapped_column(String(32), nullable=True)
  is_active: Mapped[bool] = mapped_column("isActive", Boolean, nullable=False, default=True)
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  updated_at: Mapped[datetime] = mapped_column(
    "updatedAt",
    DateTime(timezone=True),
    nullable=False,
    default=lambda: datetime.now(timezone.utc),
    onupdate=lambda: datetime.now(timezone.utc),
  )

  transactions: Mapped[list["Transaction"]] = relationship(back_populates="category")
  budget_allocations: Mapped[list["MonthlyBudgetAllocation"]] = relationship(
    back_populates="category"
  )


class Transaction(Base):
  __tablename__ = "Transaction"
  __table_args__ = (
    CheckConstraint(
      '"transactionType" IN (\'income\', \'expense\', \'swapping\')', name="ck_transaction_type"
    ),
    CheckConstraint("amount > 0", name="ck_transaction_amount_positive"),
    CheckConstraint(
      "currency IN ('USD', 'EUR', 'GBP', 'AUD', 'JPY', 'CNY', 'VND')",
      name="ck_transaction_currency",
    ),
    Index("ix_transaction_user_occurred_at", "userId", "occurredAt"),
    Index("ix_transaction_category_id", "categoryId"),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  user_id: Mapped[str] = mapped_column(
    "userId", ForeignKey("User.id", ondelete="CASCADE"), nullable=False
  )
  transaction_type: Mapped[str] = mapped_column("transactionType", String(16), nullable=False)
  category_id: Mapped[str | None] = mapped_column(
    "categoryId", ForeignKey("Category.id", ondelete="RESTRICT"), nullable=True
  )
  amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
  currency: Mapped[str] = mapped_column(String(3), nullable=False)
  occurred_at: Mapped[datetime] = mapped_column("occurredAt", DateTime(timezone=True), nullable=False)
  description: Mapped[str | None] = mapped_column(String(240), nullable=True)
  source: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
  external_id: Mapped[str | None] = mapped_column("externalId", String(255), nullable=True)
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  updated_at: Mapped[datetime] = mapped_column(
    "updatedAt",
    DateTime(timezone=True),
    nullable=False,
    default=lambda: datetime.now(timezone.utc),
    onupdate=lambda: datetime.now(timezone.utc),
  )

  category: Mapped[Category | None] = relationship(back_populates="transactions", lazy="joined")


class SavingPot(Base):
  __tablename__ = "SavingPot"
  __table_args__ = (
    UniqueConstraint("userId", name="uq_saving_pot_user"),
    CheckConstraint(
      "currency IN ('USD', 'EUR', 'GBP', 'AUD', 'JPY', 'CNY', 'VND')",
      name="ck_saving_pot_currency",
    ),
    Index("ix_saving_pot_user_id", "userId"),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  user_id: Mapped[str] = mapped_column(
    "userId", ForeignKey("User.id", ondelete="CASCADE"), nullable=False
  )
  balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
  currency: Mapped[str] = mapped_column(String(3), nullable=False)
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  updated_at: Mapped[datetime] = mapped_column(
    "updatedAt",
    DateTime(timezone=True),
    nullable=False,
    default=lambda: datetime.now(timezone.utc),
    onupdate=lambda: datetime.now(timezone.utc),
  )

  applications: Mapped[list["SavingPotMonthApplication"]] = relationship(
    back_populates="saving_pot",
    cascade="all, delete-orphan",
  )
  entries: Mapped[list["SavingPotEntry"]] = relationship(
    back_populates="saving_pot",
    cascade="all, delete-orphan",
  )


class SavingPotMonthApplication(Base):
  __tablename__ = "SavingPotMonthApplication"
  __table_args__ = (
    UniqueConstraint(
      "savingPotId", "year", "month", name="uq_saving_pot_month_application"
    ),
    CheckConstraint('"month" >= 1 AND "month" <= 12', name="ck_saving_pot_app_month"),
    CheckConstraint(
      "currency IN ('USD', 'EUR', 'GBP', 'AUD', 'JPY', 'CNY', 'VND')",
      name="ck_saving_pot_app_currency",
    ),
    Index("ix_saving_pot_month_application_pot_id", "savingPotId"),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  saving_pot_id: Mapped[str] = mapped_column(
    "savingPotId", ForeignKey("SavingPot.id", ondelete="CASCADE"), nullable=False
  )
  year: Mapped[int] = mapped_column(Integer, nullable=False)
  month: Mapped[int] = mapped_column(Integer, nullable=False)
  amount_applied: Mapped[Decimal] = mapped_column("amountApplied", Numeric(18, 2), nullable=False)
  currency: Mapped[str] = mapped_column(String(3), nullable=False)
  applied_at: Mapped[datetime] = mapped_column(
    "appliedAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )

  saving_pot: Mapped[SavingPot] = relationship(back_populates="applications")


class SavingPotEntry(Base):
  __tablename__ = "SavingPotEntry"
  __table_args__ = (
    CheckConstraint(
      '"entryType" IN ('
      "'opening', 'manual_add', 'manual_subtract', 'balance_correction', "
      "'month_apply', 'month_reconciliation', 'legacy_baseline', 'saving_transaction'"
      ")",
      name="ck_saving_pot_entry_type",
    ),
    CheckConstraint(
      "currency IN ('USD', 'EUR', 'GBP', 'AUD', 'JPY', 'CNY', 'VND')",
      name="ck_saving_pot_entry_currency",
    ),
    CheckConstraint(
      '("month" IS NULL AND "year" IS NULL) OR '
      '("month" IS NOT NULL AND "year" IS NOT NULL AND "month" >= 1 AND "month" <= 12)',
      name="ck_saving_pot_entry_year_month",
    ),
    Index("ix_saving_pot_entry_pot_created", "savingPotId", "createdAt"),
    Index("ix_saving_pot_entry_source_transaction", "savingPotId", "sourceTransactionId"),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  saving_pot_id: Mapped[str] = mapped_column(
    "savingPotId", ForeignKey("SavingPot.id", ondelete="CASCADE"), nullable=False
  )
  entry_type: Mapped[str] = mapped_column("entryType", String(32), nullable=False)
  amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
  currency: Mapped[str] = mapped_column(String(3), nullable=False)
  year: Mapped[int | None] = mapped_column(Integer, nullable=True)
  month: Mapped[int | None] = mapped_column(Integer, nullable=True)
  note: Mapped[str | None] = mapped_column(String(240), nullable=True)
  source_transaction_id: Mapped[str | None] = mapped_column("sourceTransactionId", String(36), nullable=True)
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )

  saving_pot: Mapped[SavingPot] = relationship(back_populates="entries")


class RecurringExpense(Base):
  __tablename__ = "RecurringExpense"
  __table_args__ = (Index("ix_recurring_expense_user_id", "userId"),)

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  user_id: Mapped[str] = mapped_column(
    "userId", ForeignKey("User.id", ondelete="CASCADE"), nullable=False
  )
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  updated_at: Mapped[datetime] = mapped_column(
    "updatedAt",
    DateTime(timezone=True),
    nullable=False,
    default=lambda: datetime.now(timezone.utc),
    onupdate=lambda: datetime.now(timezone.utc),
  )

  revisions: Mapped[list["RecurringExpenseRevision"]] = relationship(
    back_populates="recurring_expense",
    cascade="all, delete-orphan",
    order_by="RecurringExpenseRevision.effective_from_month",
  )


class RecurringExpenseRevision(Base):
  __tablename__ = "RecurringExpenseRevision"
  __table_args__ = (
    CheckConstraint("amount > 0", name="ck_recurring_expense_revision_amount"),
    CheckConstraint(
      '"dueDay" >= 1 AND "dueDay" <= 31',
      name="ck_recurring_expense_revision_due_day",
    ),
    CheckConstraint(
      "currency IN ('USD', 'EUR', 'GBP', 'AUD', 'JPY', 'CNY', 'VND')",
      name="ck_recurring_expense_revision_currency",
    ),
    CheckConstraint(
      '"effectiveUntilMonth" IS NULL OR "effectiveUntilMonth" >= "effectiveFromMonth"',
      name="ck_recurring_expense_revision_interval",
    ),
    Index("ix_recurring_expense_revision_series", "recurringExpenseId"),
    Index(
      "ix_recurring_expense_revision_effective",
      "effectiveFromMonth",
      "effectiveUntilMonth",
    ),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  recurring_expense_id: Mapped[str] = mapped_column(
    "recurringExpenseId",
    ForeignKey("RecurringExpense.id", ondelete="CASCADE"),
    nullable=False,
  )
  name: Mapped[str] = mapped_column(String(120), nullable=False)
  category_id: Mapped[str] = mapped_column(
    "categoryId", ForeignKey("Category.id", ondelete="RESTRICT"), nullable=False
  )
  amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
  currency: Mapped[str] = mapped_column(String(3), nullable=False)
  due_day: Mapped[int] = mapped_column("dueDay", Integer, nullable=False)
  effective_from_month: Mapped[datetime] = mapped_column(
    "effectiveFromMonth", DateTime(timezone=True), nullable=False
  )
  effective_until_month: Mapped[datetime | None] = mapped_column(
    "effectiveUntilMonth", DateTime(timezone=True), nullable=True
  )
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )

  recurring_expense: Mapped[RecurringExpense] = relationship(back_populates="revisions")
  category: Mapped[Category] = relationship(lazy="joined")


class RecurringIncome(Base):
  __tablename__ = "RecurringIncome"
  __table_args__ = (Index("ix_recurring_income_user_id", "userId"),)

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  user_id: Mapped[str] = mapped_column(
    "userId", ForeignKey("User.id", ondelete="CASCADE"), nullable=False
  )
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  updated_at: Mapped[datetime] = mapped_column(
    "updatedAt",
    DateTime(timezone=True),
    nullable=False,
    default=lambda: datetime.now(timezone.utc),
    onupdate=lambda: datetime.now(timezone.utc),
  )

  revisions: Mapped[list["RecurringIncomeRevision"]] = relationship(
    back_populates="recurring_income",
    cascade="all, delete-orphan",
    order_by="RecurringIncomeRevision.effective_from_month",
  )


class RecurringIncomeRevision(Base):
  __tablename__ = "RecurringIncomeRevision"
  __table_args__ = (
    CheckConstraint("amount > 0", name="ck_recurring_income_revision_amount"),
    CheckConstraint(
      '"expectedDay" >= 1 AND "expectedDay" <= 31',
      name="ck_recurring_income_revision_expected_day",
    ),
    CheckConstraint(
      "currency IN ('USD', 'EUR', 'GBP', 'AUD', 'JPY', 'CNY', 'VND')",
      name="ck_recurring_income_revision_currency",
    ),
    CheckConstraint(
      '"effectiveUntilMonth" IS NULL OR "effectiveUntilMonth" >= "effectiveFromMonth"',
      name="ck_recurring_income_revision_interval",
    ),
    Index("ix_recurring_income_revision_series", "recurringIncomeId"),
    Index(
      "ix_recurring_income_revision_effective",
      "effectiveFromMonth",
      "effectiveUntilMonth",
    ),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  recurring_income_id: Mapped[str] = mapped_column(
    "recurringIncomeId",
    ForeignKey("RecurringIncome.id", ondelete="CASCADE"),
    nullable=False,
  )
  name: Mapped[str] = mapped_column(String(120), nullable=False)
  category_id: Mapped[str] = mapped_column(
    "categoryId", ForeignKey("Category.id", ondelete="RESTRICT"), nullable=False
  )
  amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
  currency: Mapped[str] = mapped_column(String(3), nullable=False)
  expected_day: Mapped[int] = mapped_column("expectedDay", Integer, nullable=False)
  effective_from_month: Mapped[datetime] = mapped_column(
    "effectiveFromMonth", DateTime(timezone=True), nullable=False
  )
  effective_until_month: Mapped[datetime | None] = mapped_column(
    "effectiveUntilMonth", DateTime(timezone=True), nullable=True
  )
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )

  recurring_income: Mapped[RecurringIncome] = relationship(back_populates="revisions")
  category: Mapped[Category] = relationship(lazy="joined")


class MonthlyBudget(Base):
  __tablename__ = "MonthlyBudget"
  __table_args__ = (
    UniqueConstraint("userId", "year", "month", name="uq_monthly_budget_user_month"),
    CheckConstraint('"year" >= 1 AND "year" <= 9999', name="ck_monthly_budget_year"),
    CheckConstraint('"month" >= 1 AND "month" <= 12', name="ck_monthly_budget_month"),
    CheckConstraint(
      "currency IN ('USD', 'EUR', 'GBP', 'AUD', 'JPY', 'CNY', 'VND')",
      name="ck_monthly_budget_currency",
    ),
    CheckConstraint(
      '"plannedSavingsAmount" >= 0', name="ck_monthly_budget_planned_savings"
    ),
    Index("ix_monthly_budget_user_id", "userId"),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  user_id: Mapped[str] = mapped_column(
    "userId", ForeignKey("User.id", ondelete="CASCADE"), nullable=False
  )
  year: Mapped[int] = mapped_column(Integer, nullable=False)
  month: Mapped[int] = mapped_column(Integer, nullable=False)
  currency: Mapped[str] = mapped_column(String(3), nullable=False)
  planned_savings_amount: Mapped[Decimal] = mapped_column(
    "plannedSavingsAmount", Numeric(18, 2), nullable=False, default=Decimal("0.00")
  )
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  updated_at: Mapped[datetime] = mapped_column(
    "updatedAt",
    DateTime(timezone=True),
    nullable=False,
    default=lambda: datetime.now(timezone.utc),
    onupdate=lambda: datetime.now(timezone.utc),
  )

  allocations: Mapped[list["MonthlyBudgetAllocation"]] = relationship(
    back_populates="monthly_budget",
    cascade="all, delete-orphan",
    passive_deletes=True,
    order_by="MonthlyBudgetAllocation.created_at",
  )


class MonthlyBudgetAllocation(Base):
  __tablename__ = "MonthlyBudgetAllocation"
  __table_args__ = (
    UniqueConstraint(
      "monthlyBudgetId", "categoryId", name="uq_monthly_budget_allocation_category"
    ),
    CheckConstraint("amount > 0", name="ck_monthly_budget_allocation_amount"),
    Index("ix_monthly_budget_allocation_budget_id", "monthlyBudgetId"),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  monthly_budget_id: Mapped[str] = mapped_column(
    "monthlyBudgetId", ForeignKey("MonthlyBudget.id", ondelete="CASCADE"), nullable=False
  )
  category_id: Mapped[str] = mapped_column(
    "categoryId", ForeignKey("Category.id", ondelete="RESTRICT"), nullable=False
  )
  amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  updated_at: Mapped[datetime] = mapped_column(
    "updatedAt",
    DateTime(timezone=True),
    nullable=False,
    default=lambda: datetime.now(timezone.utc),
    onupdate=lambda: datetime.now(timezone.utc),
  )

  monthly_budget: Mapped[MonthlyBudget] = relationship(back_populates="allocations")
  category: Mapped[Category] = relationship(back_populates="budget_allocations", lazy="joined")


class MonthlyClose(Base):
  __tablename__ = "MonthlyClose"
  __table_args__ = (
    UniqueConstraint("userId", "year", "month", name="uq_monthly_close_user_month"),
    CheckConstraint('"year" >= 1 AND "year" <= 9999', name="ck_monthly_close_year"),
    CheckConstraint('"month" >= 1 AND "month" <= 12', name="ck_monthly_close_month"),
    Index("ix_monthly_close_user_id", "userId"),
    Index("ix_monthly_close_user_year_month", "userId", "year", "month"),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  user_id: Mapped[str] = mapped_column(
    "userId", ForeignKey("User.id", ondelete="CASCADE"), nullable=False
  )
  year: Mapped[int] = mapped_column(Integer, nullable=False)
  month: Mapped[int] = mapped_column(Integer, nullable=False)
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )
  updated_at: Mapped[datetime] = mapped_column(
    "updatedAt",
    DateTime(timezone=True),
    nullable=False,
    default=lambda: datetime.now(timezone.utc),
    onupdate=lambda: datetime.now(timezone.utc),
  )

  snapshots: Mapped[list["MonthlyCloseSnapshot"]] = relationship(
    back_populates="monthly_close",
    cascade="all, delete-orphan",
    passive_deletes=True,
    order_by="MonthlyCloseSnapshot.revision_number",
  )


class MonthlyCloseSnapshot(Base):
  __tablename__ = "MonthlyCloseSnapshot"
  __table_args__ = (
    UniqueConstraint(
      "monthlyCloseId", "revisionNumber", name="uq_monthly_close_snapshot_revision"
    ),
    CheckConstraint('"revisionNumber" >= 1', name="ck_monthly_close_snapshot_revision"),
    CheckConstraint(
      '"reportingCurrency" IN (\'USD\', \'EUR\', \'GBP\', \'AUD\', \'JPY\', \'CNY\', \'VND\')',
      name="ck_monthly_close_snapshot_reporting_currency",
    ),
    CheckConstraint(
      '"budgetCurrency" IS NULL OR "budgetCurrency" IN '
      "('USD', 'EUR', 'GBP', 'AUD', 'JPY', 'CNY', 'VND')",
      name="ck_monthly_close_snapshot_budget_currency",
    ),
    CheckConstraint(
      '"savingPotCurrency" IS NULL OR "savingPotCurrency" IN '
      "('USD', 'EUR', 'GBP', 'AUD', 'JPY', 'CNY', 'VND')",
      name="ck_monthly_close_snapshot_saving_pot_currency",
    ),
    Index("ix_monthly_close_snapshot_close_id", "monthlyCloseId"),
  )

  id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
  monthly_close_id: Mapped[str] = mapped_column(
    "monthlyCloseId",
    ForeignKey("MonthlyClose.id", ondelete="CASCADE"),
    nullable=False,
  )
  revision_number: Mapped[int] = mapped_column("revisionNumber", Integer, nullable=False)
  reporting_currency: Mapped[str] = mapped_column("reportingCurrency", String(3), nullable=False)

  scheduled_income_total: Mapped[Decimal] = mapped_column(
    "scheduledIncomeTotal", Numeric(18, 2), nullable=False
  )
  manual_income_total: Mapped[Decimal] = mapped_column(
    "manualIncomeTotal", Numeric(18, 2), nullable=False
  )
  income_total: Mapped[Decimal] = mapped_column("incomeTotal", Numeric(18, 2), nullable=False)
  fixed_expense_total: Mapped[Decimal] = mapped_column(
    "fixedExpenseTotal", Numeric(18, 2), nullable=False
  )
  variable_expense_total: Mapped[Decimal] = mapped_column(
    "variableExpenseTotal", Numeric(18, 2), nullable=False
  )
  loan_payment_total: Mapped[Decimal] = mapped_column(
    "loanPaymentTotal", Numeric(18, 2), nullable=False
  )
  expense_total: Mapped[Decimal] = mapped_column("expenseTotal", Numeric(18, 2), nullable=False)
  net_cash_flow: Mapped[Decimal] = mapped_column("netCashFlow", Numeric(18, 2), nullable=False)

  manual_transaction_count: Mapped[int] = mapped_column(
    "manualTransactionCount", Integer, nullable=False
  )
  scheduled_income_count: Mapped[int] = mapped_column(
    "scheduledIncomeCount", Integer, nullable=False
  )
  fixed_expense_count: Mapped[int] = mapped_column("fixedExpenseCount", Integer, nullable=False)
  loan_payment_count: Mapped[int] = mapped_column("loanPaymentCount", Integer, nullable=False)

  has_budget: Mapped[bool] = mapped_column("hasBudget", Boolean, nullable=False)
  budget_currency: Mapped[str | None] = mapped_column("budgetCurrency", String(3), nullable=True)
  planned_savings_amount: Mapped[Decimal | None] = mapped_column(
    "plannedSavingsAmount", Numeric(18, 2), nullable=True
  )
  planned_variable_budget_total: Mapped[Decimal | None] = mapped_column(
    "plannedVariableBudgetTotal", Numeric(18, 2), nullable=True
  )
  budget_actual_variable_expense_total: Mapped[Decimal | None] = mapped_column(
    "budgetActualVariableExpenseTotal", Numeric(18, 2), nullable=True
  )
  unallocated_buffer: Mapped[Decimal | None] = mapped_column(
    "unallocatedBuffer", Numeric(18, 2), nullable=True
  )
  safe_to_spend: Mapped[Decimal | None] = mapped_column(
    "safeToSpend", Numeric(18, 2), nullable=True
  )
  unbudgeted_spend_total: Mapped[Decimal | None] = mapped_column(
    "unbudgetedSpendTotal", Numeric(18, 2), nullable=True
  )
  budget_comparison_complete: Mapped[bool | None] = mapped_column(
    "budgetComparisonComplete", Boolean, nullable=True
  )

  saving_pot_exists: Mapped[bool] = mapped_column("savingPotExists", Boolean, nullable=False)
  saving_pot_applicable: Mapped[bool] = mapped_column(
    "savingPotApplicable", Boolean, nullable=False
  )
  saving_pot_currency: Mapped[str | None] = mapped_column(
    "savingPotCurrency", String(3), nullable=True
  )
  saving_pot_month_applied_amount: Mapped[Decimal | None] = mapped_column(
    "savingPotMonthAppliedAmount", Numeric(18, 2), nullable=True
  )
  saving_pot_synced: Mapped[bool | None] = mapped_column(
    "savingPotSynced", Boolean, nullable=True
  )

  conversion_complete: Mapped[bool] = mapped_column(
    "conversionComplete", Boolean, nullable=False
  )
  note: Mapped[str | None] = mapped_column(String(240), nullable=True)
  closed_at: Mapped[datetime] = mapped_column("closedAt", DateTime(timezone=True), nullable=False)
  created_at: Mapped[datetime] = mapped_column(
    "createdAt", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
  )

  monthly_close: Mapped[MonthlyClose] = relationship(back_populates="snapshots")
