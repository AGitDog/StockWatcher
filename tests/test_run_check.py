"""The backup start of the nightly chain runs only when the trading day is not done yet."""
import json
from datetime import datetime, timezone

import run_check
import stock_agent


def _at(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def _state(tmp_path, day):
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"portfolios": {"bot": {"last_decision": day}, "rank": {"last_decision": day}}}), encoding="utf-8")
    return path


def test_same_day_rule_as_stock_agent():
    assert run_check.SNAPSHOT_DAY_SHIFT_HOURS == stock_agent.SNAPSHOT_DAY_SHIFT_HOURS


def test_backup_skips_a_finished_day(tmp_path):
    path = _state(tmp_path, "2026-11-09")
    assert run_check.needs_run(_at("2026-11-10T03:35:00"), path) is False
    assert run_check.needs_run(_at("2026-11-09T21:35:00"), path) is False


def test_backup_runs_when_the_main_start_was_skipped(tmp_path):
    path = _state(tmp_path, "2026-11-06")
    assert run_check.needs_run(_at("2026-11-10T03:35:00"), path) is True
    assert run_check.needs_run(_at("2026-11-09T21:35:00"), path) is True


def test_no_run_during_trading_hours_or_for_weekends(tmp_path):
    path = _state(tmp_path, "2026-11-06")
    assert run_check.needs_run(_at("2026-11-10T12:00:00"), path) is False  # prices would be half a day
    assert run_check.needs_run(_at("2026-11-08T03:35:00"), path) is False  # Saturday's trading day


def test_saturday_backup_still_counts_for_friday(tmp_path):
    path = _state(tmp_path, "2026-11-05")
    assert run_check.needs_run(_at("2026-11-07T03:35:00"), path) is True
    # Even a 16h-delayed run arriving Saturday afternoon catches up Friday and records it under Friday's date
    assert run_check.needs_run(_at("2026-11-07T14:35:00"), path) is True
    assert run_check.trading_day(_at("2026-11-07T14:35:00")) == "2026-11-06"
    assert stock_agent.snapshot_day(_at("2026-11-07T14:35:00")) == "2026-11-06"
    # Once Friday is done, Saturday skips; Sunday never runs even if Friday was missed
    done = _state(tmp_path, "2026-11-06")
    assert run_check.needs_run(_at("2026-11-07T14:35:00"), done) is False
    assert run_check.needs_run(_at("2026-11-08T14:35:00"), path) is False
    assert run_check.needs_run(_at("2026-11-09T03:35:00"), path) is False  # Monday early morning -> Sunday -> False


def test_four_hour_grid_survives_any_github_delay(tmp_path):
    """Whatever constant delay (0..23h) GitHub adds to the 4-hour cron grid, at least two runs hit 2026-12-09's safe window."""
    from datetime import timedelta

    path = _state(tmp_path, "2026-12-08")
    # Check across 48h of scheduled 4-hour triggers so delayed triggers for trading day 2026-12-09 are all included
    start = _at("2026-12-09T01:35:00")
    base_triggers = [start + timedelta(hours=4 * k) for k in range(12)]
    for delay_hours in range(24):
        hits = [
            t + timedelta(hours=delay_hours)
            for t in base_triggers
            if run_check.trading_day(t + timedelta(hours=delay_hours)) == "2026-12-09"
            and run_check.needs_run(t + timedelta(hours=delay_hours), path)
        ]
        assert len(hits) >= 2, f"Delay {delay_hours}h left fewer than 2 runnable slots for 2026-12-09"


def test_snapshot_now_utc_env_pins_chain_day(monkeypatch, tmp_path):
    """All jobs in a chain share SNAPSHOT_NOW_UTC so crossing 08:00/09:00 UTC mid-chain never splits the day."""
    monkeypatch.setenv("SNAPSHOT_NOW_UTC", "2026-12-10T07:45:00Z")
    path = _state(tmp_path, "2026-12-08")
    assert run_check.needs_run(state_path=path) is True
    assert stock_agent.snapshot_day() == "2026-12-09"


def test_missing_state_means_run(tmp_path):
    assert run_check.needs_run(_at("2026-11-09T21:35:00"), tmp_path / "none.json") is True
