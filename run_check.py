"""Decide whether the nightly chain still has to run (light: no pandas, no yfinance).

    python run_check.py            prints "true" or "false"

The chain is scheduled every 4 hours, because GitHub can delay scheduled runs by 12 to 16 hours.
Only runs arriving outside weekday trading hours (or on Saturday if Friday was missed) execute,
and only when the bot has not decided for that trading day yet.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

STATE_FILE = Path("bot_depot/state.json")
SNAPSHOT_DAY_SHIFT_HOURS = 9  # same as stock_agent.SNAPSHOT_DAY_SHIFT_HOURS (checked by a test)
MORNING_CUTOFF_HOUR = 8       # Europe opens at 08:00 UTC; chains started before stay pinned via SNAPSHOT_NOW_UTC
EVENING_OPEN_HOUR = 21        # US closes at 21:00 UTC


def _resolve_utc_now(now: datetime | None = None) -> datetime:
    if now is not None:
        return now
    raw = os.environ.get("SNAPSHOT_NOW_UTC", "").strip()
    if raw:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def trading_day(now: datetime) -> str:
    day = (now - timedelta(hours=SNAPSHOT_DAY_SHIFT_HOURS)).date()
    if day.weekday() == 5:  # Saturday catch-up still belongs to Friday's completed session
        day -= timedelta(days=1)
    return day.isoformat()


def needs_run(now: datetime | None = None, state_path: Path = STATE_FILE) -> bool:
    now = _resolve_utc_now(now)
    if now.weekday() == 6:
        return False  # Sunday is reserved for the weekly check; no trading day to close
    if now.weekday() < 5 and MORNING_CUTOFF_HOUR <= now.hour < EVENING_OPEN_HOUR:
        return False  # weekday trading hours: exchanges trade again, prices would be half a day
    day = trading_day(now)
    if datetime.fromisoformat(day).weekday() >= 5:
        return False  # Monday morning before 09:00 UTC shifts to Sunday -> nothing to run
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    portfolios = state.get("portfolios", {}).values()
    return not portfolios or any(p.get("last_decision") != day for p in portfolios)


if __name__ == "__main__":
    print("true" if needs_run() else "false")
    sys.exit(0)
