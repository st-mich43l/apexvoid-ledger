"""Saving Pot persistence helpers shared by the pot router and Monthly Close."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from .cashflow import as_utc, normalize_category_name, reporting_date, reporting_month
from .cashflow_report import MONEY_QUANTUM
from .exchange_rates import (
  ExchangeRateProviderError,
  FrankfurterExchangeRateProvider,
  quote_for_date,
)
from .models import Category, SavingPot, SavingPotEntry, SavingPotMonthApplication, Transaction


def get_pot(db: Session, user_id: str, *, for_update: bool = False) -> SavingPot | None:
  # Use selectinload (not joinedload): Postgres rejects FOR UPDATE on the
  # nullable side of an outer join when locking a pot with its applications.
  query = (
    db.query(SavingPot)
    .options(selectinload(SavingPot.applications))
    .filter(SavingPot.user_id == user_id)
  )
  if for_update:
    query = query.with_for_update(of=SavingPot)
  return query.first()


def add_entry(
  db: Session,
  pot: SavingPot,
  *,
  entry_type: str,
  amount: Decimal,
  now: datetime,
  year: int | None = None,
  month: int | None = None,
  note: str | None = None,
  source_transaction_id: str | None = None,
) -> SavingPotEntry:
  stamp = now
  latest = (
    db.query(SavingPotEntry.created_at)
    .filter(SavingPotEntry.saving_pot_id == pot.id)
    .order_by(SavingPotEntry.created_at.desc())
    .first()
  )
  if latest and latest[0] is not None and as_utc(latest[0]) >= as_utc(now):
    stamp = as_utc(latest[0]) + timedelta(microseconds=1)

  entry = SavingPotEntry(
    saving_pot_id=pot.id,
    entry_type=entry_type,
    amount=amount,
    currency=pot.currency,
    year=year,
    month=month,
    note=note,
    source_transaction_id=source_transaction_id,
    created_at=stamp,
  )
  db.add(entry)
  return entry


def pot_applies_to_month(pot: SavingPot, year: int, month: int) -> bool:
  created = as_utc(pot.created_at)
  return (created.year, created.month) <= (year, month)


def month_application(
  pot: SavingPot, year: int, month: int
) -> SavingPotMonthApplication | None:
  return next(
    (item for item in pot.applications if item.year == year and item.month == month),
    None,
  )


def synchronize_saving_transaction(
  db: Session,
  user_id: str,
  transaction_id: str,
  transaction: Transaction | None,
  rate_provider: FrankfurterExchangeRateProvider,
  *,
  enabled: bool = True,
  now: datetime | None = None,
) -> bool:
  """Apply only the delta from one explicitly categorized Saving transaction.

  Repeated calls are idempotent. Edits, category changes, and deletion reverse
  or adjust the transaction's prior contribution instead of recalculating the
  month's net Cash Flow.
  """
  pot = get_pot(db, user_id, for_update=True)
  if pot is None:
    return False

  applied = db.query(func.coalesce(func.sum(SavingPotEntry.amount), 0)).filter(
    SavingPotEntry.saving_pot_id == pot.id,
    SavingPotEntry.entry_type == "saving_transaction",
    SavingPotEntry.source_transaction_id == transaction_id,
  ).scalar()
  previous = Decimal(applied or 0).quantize(MONEY_QUANTUM)

  desired = Decimal("0.00")
  category = (
    db.query(Category)
    .filter(Category.id == transaction.category_id, Category.user_id == user_id)
    .first()
    if transaction is not None
    else None
  )
  saving_category = bool(
    enabled
    and transaction is not None
    and transaction.user_id == user_id
    and as_utc(transaction.created_at) >= as_utc(pot.created_at)
    and transaction.transaction_type == "expense"
    and category is not None
    and category.category_type == "expense"
    and category.normalized_name == normalize_category_name("Saving")
  )
  if saving_category:
    amount = Decimal(transaction.amount)
    if transaction.currency != pot.currency:
      transaction_day = reporting_date(transaction.occurred_at)
      try:
        rates = rate_provider.get_rates(
          transaction.currency,
          pot.currency,
          transaction_day - timedelta(days=7),
          transaction_day,
        )
      except ExchangeRateProviderError as error:
        db.rollback()
        raise HTTPException(
          status_code=503,
          detail="Saving transaction could not update the Saving Pot because exchange rates are unavailable",
        ) from error
      quote = quote_for_date(rates, transaction_day)
      if quote is None:
        db.rollback()
        raise HTTPException(
          status_code=503,
          detail="Saving transaction could not update the Saving Pot because no historical exchange rate is available",
        )
      amount *= quote.rate
    desired = amount.quantize(MONEY_QUANTUM)

  delta = (desired - previous).quantize(MONEY_QUANTUM)
  if delta == 0:
    return False

  now = as_utc(now or datetime.now(timezone.utc))
  pot.balance = (Decimal(pot.balance) + delta).quantize(MONEY_QUANTUM)
  pot.updated_at = now
  year = month = None
  note = "Saving transaction removed or reclassified"
  if transaction is not None:
    year, month = reporting_month(transaction.occurred_at)
    note = f"Saving transaction: {transaction.description or transaction.id}"
  add_entry(
    db,
    pot,
    entry_type="saving_transaction",
    amount=delta,
    now=now,
    year=year,
    month=month,
    note=note[:240],
    source_transaction_id=transaction_id,
  )
  db.flush()
  return True
