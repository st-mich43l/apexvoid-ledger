from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_serializer, field_validator
from pydantic.alias_generators import to_camel

LoanType = Literal["secured", "unsecured"]
ScheduleStatus = Literal["completed", "current", "upcoming"]
CashFlowType = Literal["income", "expense"]
TransactionType = Literal["income", "expense", "swapping"]
TransactionSource = Literal["manual", "sepay"]

USERNAME_PATTERN = r"^[a-zA-Z0-9_.-]+$"

# Mirrors frontend/src/lib/currency.ts's SUPPORTED_CURRENCIES — keep in sync.
CurrencyCode = Literal["USD", "EUR", "GBP", "AUD", "JPY", "CNY", "VND"]

# Trims whitespace before the length check runs, so "   " is caught by
# min_length just like "" is — not just rejected-if-literally-empty.
BankName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
DisbursementAmount = Annotated[Decimal, Field(gt=0)]
InterestRatePerYear = Annotated[Decimal, Field(ge=0, le=100)]
DurationMonths = Annotated[int, Field(ge=1, le=600)]
CategoryName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
TransactionAmount = Annotated[Decimal, Field(gt=0)]


def _to_js_iso(dt: datetime) -> str:
  if dt.tzinfo is None:
    dt = dt.replace(tzinfo=timezone.utc)
  return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class CamelModel(BaseModel):
  model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class LoanCreate(CamelModel):
  bank_name: BankName
  open_date: datetime
  disbursement_amount: DisbursementAmount
  currency: CurrencyCode | None = None
  interest_rate_per_year: InterestRatePerYear
  duration_months: DurationMonths
  loan_type: LoanType = "unsecured"


class LoanUpdate(CamelModel):
  # Same constraints as LoanCreate, just optional - a field that IS supplied
  # must satisfy the same rules as at creation time; only its absence is
  # allowed (a partial update, via exclude_unset in the router).
  bank_name: BankName | None = None
  open_date: datetime | None = None
  disbursement_amount: DisbursementAmount | None = None
  currency: CurrencyCode | None = None
  interest_rate_per_year: InterestRatePerYear | None = None
  duration_months: DurationMonths | None = None
  loan_type: LoanType | None = None


class LoanRead(CamelModel):
  id: str
  bank_name: str
  open_date: datetime
  disbursement_amount: float
  currency: CurrencyCode
  interest_rate_per_year: float
  duration_months: int
  loan_type: LoanType
  created_at: datetime
  updated_at: datetime
  days_elapsed: int
  days_remaining: int
  terms_elapsed: int
  terms_remaining: int
  is_matured: bool
  maturity_date: datetime
  accrued_interest: float
  current_balance: float
  monthly_payment: float
  # Backward-compatible alias for clients using the original, misleading
  # field name. Both values are the schedule's contractual monthly payment.
  monthly_interest: float

  @field_serializer("open_date", "created_at", "updated_at", "maturity_date")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


class LoanScheduleItemRead(CamelModel):
  term: int
  due_date: datetime
  opening_principal: float
  payment: float
  principal: float
  interest: float
  closing_principal: float
  status: ScheduleStatus

  @field_serializer("due_date")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


class LoanDetailRead(CamelModel):
  """Loan detail summary — everything the analytics page's header, summary
  cards, charts, and progress section need, minus the term-by-term
  schedule (see GET /api/loans/{id}/schedule). Self-sufficient (includes
  the loan's static fields, not just the schedule-derived ones) so the
  frontend can load this page directly - e.g. a refresh or a bookmarked
  link - without depending on already having fetched the loan list.
  """

  id: str
  bank_name: str
  loan_type: LoanType
  disbursement_amount: float
  currency: CurrencyCode
  interest_rate_per_year: float
  open_date: datetime
  maturity_date: datetime
  duration_months: int
  terms_elapsed: int
  terms_remaining: int
  days_remaining: int
  is_matured: bool
  current_principal: float
  estimated_outstanding_balance: float
  monthly_payment: float
  total_interest: float
  total_repayment: float
  principal_repaid: float
  principal_repaid_percent: float

  @field_serializer("open_date", "maturity_date")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


class CategoryCreate(CamelModel):
  name: CategoryName
  type: CashFlowType
  icon: str | None = Field(default=None, max_length=32)

  @field_validator("icon")
  @classmethod
  def clean_icon(cls, value: str | None) -> str | None:
    if value is None:
      return None
    return value.strip() or None


class CategoryUpdate(CamelModel):
  name: CategoryName | None = None
  type: CashFlowType | None = None
  icon: str | None = Field(default=None, max_length=32)
  is_active: bool | None = None

  @field_validator("icon")
  @classmethod
  def clean_icon(cls, value: str | None) -> str | None:
    if value is None:
      return None
    return value.strip() or None


class CategoryRead(CamelModel):
  id: str
  name: str
  type: CashFlowType
  icon: str | None
  is_active: bool
  created_at: datetime
  updated_at: datetime

  @field_serializer("created_at", "updated_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


class TransactionCreate(CamelModel):
  type: TransactionType
  category_id: str | None = None
  amount: TransactionAmount
  currency: CurrencyCode | None = None
  occurred_at: datetime
  description: str | None = Field(default=None, max_length=240)

  @field_validator("description")
  @classmethod
  def clean_description(cls, value: str | None) -> str | None:
    if value is None:
      return None
    return value.strip() or None


class TransactionUpdate(CamelModel):
  type: TransactionType | None = None
  category_id: str | None = None
  amount: TransactionAmount | None = None
  currency: CurrencyCode | None = None
  occurred_at: datetime | None = None
  description: str | None = Field(default=None, max_length=240)

  @field_validator("description")
  @classmethod
  def clean_description(cls, value: str | None) -> str | None:
    if value is None:
      return None
    return value.strip() or None


class WeeklyExpenseEntryCreate(CamelModel):
  category_id: str
  amount: TransactionAmount
  description: str | None = Field(default=None, max_length=240)

  @field_validator("description")
  @classmethod
  def clean_description(cls, value: str | None) -> str | None:
    if value is None:
      return None
    return value.strip() or None


class WeeklyExpenseBatchCreate(CamelModel):
  week_ending: datetime
  currency: CurrencyCode | None = None
  entries: list[WeeklyExpenseEntryCreate] = Field(min_length=1, max_length=20)

  @field_validator("entries")
  @classmethod
  def category_once_per_week(
    cls, entries: list[WeeklyExpenseEntryCreate]
  ) -> list[WeeklyExpenseEntryCreate]:
    category_ids = [entry.category_id for entry in entries]
    if len(category_ids) != len(set(category_ids)):
      raise ValueError("Each category can appear only once in a weekly expense batch")
    return entries


class TransactionRead(CamelModel):
  id: str
  type: TransactionType
  category_id: str | None
  category_name: str
  category_icon: str | None
  amount: float
  currency: CurrencyCode
  occurred_at: datetime
  description: str | None
  source: TransactionSource
  created_at: datetime
  updated_at: datetime

  @field_serializer("occurred_at", "created_at", "updated_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


BankActivityDirection = Literal["in", "out"]
BankActivityStatus = Literal["pending_review", "processed", "unmatched", "failed"]
BankActivityClassification = Literal[
  "unreviewed",
  "income",
  "expense",
  "internal_transfer",
  "swapping",
  "loan_repayment",
  "loan_interest",
  "savings_transfer",
]


class BankActivityRead(CamelModel):
  id: str
  provider: str
  provider_transaction_id: str
  financial_account_id: str | None
  account_number_masked: str
  bank_name: str | None
  occurred_at: datetime
  direction: BankActivityDirection
  amount: float
  currency: CurrencyCode
  description: str | None
  bank_reference: str | None
  running_balance: float | None
  processing_status: BankActivityStatus
  classification: BankActivityClassification
  linked_transaction_id: str | None
  matched_kind: str | None
  matched_id: str | None
  category_id: str | None
  category_name: str | None
  category_icon: str | None
  processed_at: datetime | None
  received_at: datetime

  @field_serializer("occurred_at", "processed_at", "received_at")
  def _serialize_activity_dt(self, dt: datetime | None, _info) -> str | None:
    return _to_js_iso(dt) if dt is not None else None


class BankActivityClassify(CamelModel):
  classification: BankActivityClassification
  category_id: str | None = None


AutoRuleText = Annotated[
  str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]


class SePayCategorizationRuleRead(CamelModel):
  financial_account_id: str
  enabled: bool
  category_id: str | None
  category_name: str | None
  description_contains: str | None
  reference_contains: str | None


class SePayCategorizationRuleUpdate(CamelModel):
  enabled: bool = True
  category_id: str | None = None
  description_contains: AutoRuleText | None = None
  reference_contains: AutoRuleText | None = None


class CategorySpendingSummary(CamelModel):
  category_id: str
  name: str
  icon: str | None
  amount: float
  percent: float


class CurrencyConversionRate(CamelModel):
  source_currency: CurrencyCode
  target_currency: CurrencyCode
  rate: float
  rate_date: date


class LoanPaymentActivityRead(CamelModel):
  id: str
  loan_id: str
  bank_name: str
  term: int
  due_at: datetime
  amount: float
  currency: CurrencyCode
  reporting_amount: float | None
  reporting_currency: CurrencyCode

  @field_serializer("due_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


MonthKey = Annotated[
  str, StringConstraints(strip_whitespace=True, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
]
RecurringExpenseName = Annotated[
  str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
DueDay = Annotated[int, Field(ge=1, le=31)]


class RecurringExpenseActivityRead(CamelModel):
  id: str
  recurring_expense_id: str
  name: str
  category_id: str
  category_name: str
  category_icon: str | None
  due_at: datetime
  amount: float
  currency: CurrencyCode
  reporting_amount: float | None
  reporting_currency: CurrencyCode

  @field_serializer("due_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


class RecurringExpenseCreate(CamelModel):
  name: RecurringExpenseName
  category_id: str
  amount: TransactionAmount
  currency: CurrencyCode
  due_day: DueDay
  start_month: MonthKey
  end_month: MonthKey | None = None


class RecurringExpenseUpdate(CamelModel):
  name: RecurringExpenseName
  category_id: str
  amount: TransactionAmount
  currency: CurrencyCode
  due_day: DueDay
  effective_from_month: MonthKey
  end_month: MonthKey | None = None


class RecurringExpenseDeactivate(CamelModel):
  effective_from_month: MonthKey


class RecurringExpenseReactivate(CamelModel):
  resume_from_month: MonthKey
  name: RecurringExpenseName | None = None
  category_id: str | None = None
  amount: TransactionAmount | None = None
  currency: CurrencyCode | None = None
  due_day: DueDay | None = None
  end_month: MonthKey | None = None


class RecurringExpenseRead(CamelModel):
  id: str
  name: str
  category_id: str
  category_name: str
  category_icon: str | None
  amount: float
  currency: CurrencyCode
  due_day: int
  start_month: MonthKey
  end_month: MonthKey | None
  is_active: bool
  created_at: datetime
  updated_at: datetime

  @field_serializer("created_at", "updated_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


RecurringIncomeName = RecurringExpenseName
ExpectedDay = DueDay


class RecurringIncomeActivityRead(CamelModel):
  id: str
  recurring_income_id: str
  name: str
  category_id: str
  category_name: str
  category_icon: str | None
  expected_at: datetime
  amount: float
  currency: CurrencyCode
  reporting_amount: float | None
  reporting_currency: CurrencyCode

  @field_serializer("expected_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


class RecurringIncomeCreate(CamelModel):
  name: RecurringIncomeName
  category_id: str
  amount: TransactionAmount
  currency: CurrencyCode
  expected_day: ExpectedDay
  start_month: MonthKey
  end_month: MonthKey | None = None


class RecurringIncomeUpdate(CamelModel):
  name: RecurringIncomeName
  category_id: str
  amount: TransactionAmount
  currency: CurrencyCode
  expected_day: ExpectedDay
  effective_from_month: MonthKey
  end_month: MonthKey | None = None


class RecurringIncomeDeactivate(CamelModel):
  effective_from_month: MonthKey


class RecurringIncomeReactivate(CamelModel):
  resume_from_month: MonthKey
  name: RecurringIncomeName | None = None
  category_id: str | None = None
  amount: TransactionAmount | None = None
  currency: CurrencyCode | None = None
  expected_day: ExpectedDay | None = None
  end_month: MonthKey | None = None


class RecurringIncomeRead(CamelModel):
  id: str
  name: str
  category_id: str
  category_name: str
  category_icon: str | None
  amount: float
  currency: CurrencyCode
  expected_day: int
  start_month: MonthKey
  end_month: MonthKey | None
  is_active: bool
  created_at: datetime
  updated_at: datetime

  @field_serializer("created_at", "updated_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


class RoutineVariableCategoryRead(CamelModel):
  category_id: str
  name: str
  icon: str | None
  amount: float


class MonthlyRoutineSummary(CamelModel):
  year: int
  month: int
  currency: CurrencyCode
  expected_income_total: float
  expected_income_count: int
  expected_income: list[RecurringIncomeActivityRead]
  fixed_expense_total: float
  fixed_expense_count: int
  fixed_expenses: list[RecurringExpenseActivityRead]
  loan_payment_total: float
  loan_payment_count: int
  loan_payments: list[LoanPaymentActivityRead]
  committed_expense_total: float
  baseline_available: float
  actual_income_total: float
  actual_variable_expense_total: float
  projected_remainder: float
  variable_categories: list[RoutineVariableCategoryRead]
  converted_currencies: list[CurrencyCode]
  unconverted_currencies: list[CurrencyCode]
  conversion_rates: list[CurrencyConversionRate]
  exchange_rate_provider: str | None
  exchange_rate_provider_url: str | None


BudgetAmount = Annotated[Decimal, Field(ge=0, le=Decimal("9999999999999999.99"))]
BudgetAllocationAmount = Annotated[
  Decimal, Field(gt=0, le=Decimal("9999999999999999.99"))
]


class MonthlyBudgetAllocationInput(CamelModel):
  category_id: str
  amount: BudgetAllocationAmount


class MonthlyBudgetUpsert(CamelModel):
  currency: CurrencyCode
  planned_savings: BudgetAmount = Decimal("0.00")
  allocations: list[MonthlyBudgetAllocationInput] = Field(default_factory=list, max_length=100)

  @field_validator("allocations")
  @classmethod
  def category_once(
    cls, allocations: list[MonthlyBudgetAllocationInput]
  ) -> list[MonthlyBudgetAllocationInput]:
    category_ids = [allocation.category_id for allocation in allocations]
    if len(category_ids) != len(set(category_ids)):
      raise ValueError("Each category can appear only once in a monthly budget")
    return allocations


class MonthlyBudgetAllocationRead(CamelModel):
  category_id: str
  category_name: str
  category_icon: str | None
  category_active: bool
  allocated_amount: float
  actual_spent: float
  remaining_amount: float | None
  utilization_percent: float | None


class UnbudgetedCategoryRead(CamelModel):
  category_id: str
  category_name: str
  category_icon: str | None
  actual_spent: float


class MonthlyBudgetSummary(CamelModel):
  year: int
  month: int
  has_budget: bool
  currency: CurrencyCode
  baseline_available: float
  planned_savings_amount: float | None
  available_for_variable_planning: float | None
  planned_variable_budget_total: float | None
  unallocated_buffer: float | None
  actual_variable_expense_total: float
  remaining_variable_budget: float | None
  safe_to_spend: float | None
  daily_safe_to_spend: float | None
  unbudgeted_spend_total: float | None
  allocations: list[MonthlyBudgetAllocationRead]
  unbudgeted_categories: list[UnbudgetedCategoryRead]
  budget_comparison_complete: bool
  converted_currencies: list[CurrencyCode]
  unconverted_currencies: list[CurrencyCode]
  conversion_rates: list[CurrencyConversionRate]
  exchange_rate_provider: str | None
  exchange_rate_provider_url: str | None


class CashFlowMonthlySummary(CamelModel):
  year: int
  month: int
  currency: CurrencyCode
  income: float
  expenses: float
  net_cash_flow: float
  savings_rate_percent: float | None
  transaction_count: int
  recurring_income_total: float
  recurring_income_count: int
  recurring_incomes: list[RecurringIncomeActivityRead]
  loan_payment_count: int
  loan_payments: list[LoanPaymentActivityRead]
  fixed_expense_total: float
  fixed_expense_count: int
  variable_expense_total: float
  loan_payment_total: float
  committed_expense_total: float
  recurring_expenses: list[RecurringExpenseActivityRead]
  category_breakdown: list[CategorySpendingSummary]
  converted_currencies: list[CurrencyCode]
  unconverted_currencies: list[CurrencyCode]
  conversion_rates: list[CurrencyConversionRate]
  exchange_rate_provider: str | None
  exchange_rate_provider_url: str | None
  # Backward-compatible alias retained for older clients. Once conversion is
  # enabled, only currencies that could not be converted remain excluded.
  excluded_currencies: list[CurrencyCode]


class CashFlowTrendPoint(CamelModel):
  year: int
  month: int
  income: float
  expenses: float
  net_cash_flow: float
  savings_rate_percent: float | None
  category_breakdown: list[CategorySpendingSummary]


class CashFlowTrendSummary(CamelModel):
  start_year: int
  start_month: int
  end_year: int
  end_month: int
  month_count: int
  currency: CurrencyCode
  points: list[CashFlowTrendPoint]
  converted_currencies: list[CurrencyCode]
  unconverted_currencies: list[CurrencyCode]
  exchange_rate_provider: str | None
  exchange_rate_provider_url: str | None


SavingPotBalance = Annotated[Decimal, Field(ge=0)]
SavingPotAdjustAmount = Annotated[Decimal, Field(gt=0)]
SavingPotAdjustDirection = Literal["add", "subtract"]
SavingPotEntryType = Literal[
  "opening",
  "manual_add",
  "manual_subtract",
  "balance_correction",
  "month_apply",
  "month_reconciliation",
  "legacy_baseline",
  "saving_transaction",
]
SavingPotNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)]


class SavingPotUpsert(CamelModel):
  balance: SavingPotBalance
  currency: CurrencyCode | None = None
  note: SavingPotNote | None = None


class SavingPotAdjust(CamelModel):
  amount: SavingPotAdjustAmount
  direction: SavingPotAdjustDirection
  note: SavingPotNote | None = None


class SavingPotMonthApplicationRead(CamelModel):
  id: str
  year: int
  month: int
  amount_applied: float
  currency: CurrencyCode
  applied_at: datetime

  @field_serializer("applied_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


class SavingPotEntryRead(CamelModel):
  id: str
  entry_type: SavingPotEntryType
  amount: float
  currency: CurrencyCode
  year: int | None
  month: int | None
  note: str | None
  created_at: datetime

  @field_serializer("created_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


class SavingPotHistoryPage(CamelModel):
  items: list[SavingPotEntryRead]
  total: int
  limit: int
  offset: int


class SavingPotRead(CamelModel):
  id: str
  balance: float
  currency: CurrencyCode
  created_at: datetime
  updated_at: datetime
  applications: list[SavingPotMonthApplicationRead]
  sync_warnings: list[str] = []

  @field_serializer("created_at", "updated_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


class UserCreate(CamelModel):
  username: str = Field(min_length=3, max_length=50, pattern=USERNAME_PATTERN)
  # bcrypt silently ignores bytes past 72 — reject early instead of truncating.
  password: str = Field(min_length=8, max_length=72)
  is_admin: bool = False


class LoginRequest(CamelModel):
  username: str
  password: str


class ChangePasswordRequest(CamelModel):
  current_password: str
  new_password: str = Field(min_length=8, max_length=72)


class AdminPasswordResetRequest(CamelModel):
  new_password: str = Field(min_length=8, max_length=72)


class SetCurrencyRequest(CamelModel):
  currency: CurrencyCode


MonthlyCloseStatus = Literal[
  "in_progress",
  "ready_to_close",
  "blocked",
  "closed",
  "updating",
]
SavingPotCloseStatus = Literal[
  "not_configured",
  "not_applicable",
  "missing",
  "stale",
  "synced",
  "blocked",
  "independent",
]
CloseNote = Annotated[
  str,
  StringConstraints(strip_whitespace=True, min_length=1, max_length=240),
]


class MonthlyCloseCreate(CamelModel):
  note: CloseNote | None = None


class MonthlyCloseReclose(CamelModel):
  reason: CloseNote


class MonthlyCloseCurrentRead(CamelModel):
  reporting_currency: CurrencyCode
  scheduled_income_total: float
  manual_income_total: float
  income_total: float
  fixed_expense_total: float
  variable_expense_total: float
  loan_payment_total: float
  expense_total: float
  net_cash_flow: float
  manual_transaction_count: int
  scheduled_income_count: int
  fixed_expense_count: int
  loan_payment_count: int
  has_budget: bool
  budget_currency: CurrencyCode | None = None
  planned_savings_amount: float | None = None
  planned_variable_budget_total: float | None = None
  budget_actual_variable_expense_total: float | None = None
  unallocated_buffer: float | None = None
  safe_to_spend: float | None = None
  unbudgeted_spend_total: float | None = None
  budget_comparison_complete: bool | None = None
  savings_target_variance: float | None = None
  saving_pot_exists: bool
  saving_pot_applicable: bool
  saving_pot_currency: CurrencyCode | None = None
  saving_pot_month_applied_amount: float | None = None
  saving_pot_synced: bool | None = None
  saving_pot_status: SavingPotCloseStatus
  conversion_complete: bool
  unconverted_currencies: list[CurrencyCode]


class MonthlyCloseSnapshotRead(CamelModel):
  id: str
  revision_number: int
  reporting_currency: CurrencyCode
  scheduled_income_total: float
  manual_income_total: float
  income_total: float
  fixed_expense_total: float
  variable_expense_total: float
  loan_payment_total: float
  expense_total: float
  net_cash_flow: float
  manual_transaction_count: int
  scheduled_income_count: int
  fixed_expense_count: int
  loan_payment_count: int
  has_budget: bool
  budget_currency: CurrencyCode | None = None
  planned_savings_amount: float | None = None
  planned_variable_budget_total: float | None = None
  budget_actual_variable_expense_total: float | None = None
  unallocated_buffer: float | None = None
  safe_to_spend: float | None = None
  unbudgeted_spend_total: float | None = None
  budget_comparison_complete: bool | None = None
  saving_pot_exists: bool
  saving_pot_applicable: bool
  saving_pot_currency: CurrencyCode | None = None
  saving_pot_month_applied_amount: float | None = None
  saving_pot_synced: bool | None = None
  conversion_complete: bool
  note: str | None = None
  closed_at: datetime
  created_at: datetime

  @field_serializer("closed_at", "created_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


class MonthlyCloseDifferenceRead(CamelModel):
  field: str
  label: str
  previous_amount: float | None = None
  current_amount: float | None = None
  currency: CurrencyCode | None = None


class MonthlyCloseSummary(CamelModel):
  year: int
  month: int
  status: MonthlyCloseStatus
  close_eligible: bool
  reclose_eligible: bool
  current: MonthlyCloseCurrentRead
  latest_snapshot: MonthlyCloseSnapshotRead | None = None
  has_drift: bool
  drift_fields: list[str]
  differences: list[MonthlyCloseDifferenceRead]
  history: list[MonthlyCloseSnapshotRead]
  blockers: list[str]
  last_day: date


class UserRead(CamelModel):
  id: str
  username: str
  is_admin: bool
  must_change_password: bool
  preferred_currency: str | None
  created_at: datetime

  @field_serializer("created_at")
  def _serialize_dt(self, dt: datetime, _info) -> str:
    return _to_js_iso(dt)


BalanceStatus = Literal["verified", "stale", "unavailable", "inactive"]
SePayWebhookAuthType = Literal["none", "api_key", "hmac_sha256", "oauth2"]


class FinancialAccountRead(CamelModel):
  id: str
  provider: str
  bank_name: str
  account_number_masked: str
  account_name: str | None
  currency: CurrencyCode
  balance: float | None
  balance_status: BalanceStatus
  last_synced_at: datetime | None
  last_transaction_at: datetime | None
  last_sync_error: str | None
  webhook_auth_enabled: bool
  webhook_auth_type: SePayWebhookAuthType | None

  @field_serializer("last_synced_at", "last_transaction_at")
  def _serialize_optional_dt(self, dt: datetime | None, _info) -> str | None:
    return _to_js_iso(dt) if dt is not None else None


class SePayConnectionCreate(CamelModel):
  api_token: SecretStr = Field(min_length=16, max_length=512)
  account_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=64)]
  webhook_auth_type: SePayWebhookAuthType = "hmac_sha256"
  webhook_auth_secret: SecretStr | None = Field(default=None, max_length=1000)
  webhook_oauth_client_id: SecretStr | None = Field(default=None, max_length=500)


class NetWorthLineRead(CamelModel):
  id: str
  type: str
  name: str
  provider: str | None = None
  amount: float | None
  currency: CurrencyCode
  reporting_amount: float | None
  reporting_currency: CurrencyCode
  included: bool
  status: str
  stale: bool
  last_updated_at: datetime | None
  warning: str | None = None

  @field_serializer("last_updated_at")
  def _serialize_optional_dt(self, dt: datetime | None, _info) -> str | None:
    return _to_js_iso(dt) if dt is not None else None


class NetWorthSummaryRead(CamelModel):
  reporting_currency: CurrencyCode
  total_assets: float | None
  total_liabilities: float | None
  net_worth: float | None
  conversion_complete: bool
  valuation_complete: bool
  asset_breakdown: list[NetWorthLineRead]
  liability_breakdown: list[NetWorthLineRead]
  warnings: list[str]
  last_updated_at: datetime | None

  @field_serializer("last_updated_at")
  def _serialize_optional_dt(self, dt: datetime | None, _info) -> str | None:
    return _to_js_iso(dt) if dt is not None else None
