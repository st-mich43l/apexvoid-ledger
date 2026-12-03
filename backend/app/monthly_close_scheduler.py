"""Periodic automatic month-end snapshot worker for the API process."""

import asyncio
import logging

from .database import SessionLocal
from .exchange_rates import get_exchange_rate_provider
from .monthly_close import auto_close_latest_completed_months

logger = logging.getLogger(__name__)


def run_month_close_cycle() -> int:
  db = SessionLocal()
  try:
    return auto_close_latest_completed_months(db, get_exchange_rate_provider())
  finally:
    db.close()


async def monthly_close_worker() -> None:
  while True:
    try:
      updated = await asyncio.to_thread(run_month_close_cycle)
      if updated:
        logger.info("Automatically created or refreshed %s monthly close snapshot(s)", updated)
    except Exception:
      logger.exception("Automatic month-end close cycle failed; it will retry in one hour")
    await asyncio.sleep(60 * 60)
