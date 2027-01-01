"""Trades page as one ranked list, and the reasons behind every booking."""
import json
import re
from datetime import date
from pathlib import Path

import pytest

import app
import paper_bot as bot
from tests.test_paper_bot import _at, _bars, _item, _ranked, _snapshot, _state

CFG = bot.DEFAULT_CONFIG
REAL_STATE = Path(__file__).resolve().parent.parent / "bot_depot" / "state.json"


def _equity(state, days):
    """Equity rows from {day: {key: value}}."""
    state["equity"] = [{"day": day, **values} for day, values in days.items()]
    state["last_run"] = "2026-12-30T22:45:00Z"
    return state


def _two_depots(end="2026-11-30", bot_end=110_000.0, rank_end=90_000.0):
    return _equity(_state(), {"2026-11-02": {"etf": 100_000.0, "bot": 100_000.0, "rank": 100_000.0},
                              end: {"etf": 105_000.0, "bot": bot_end, "rank": rank_end}})


# ── list ────────────────────────────────────────────────────────────────────

def test_list_is_sorted_by_the_distance_to_the_etf_and_the_etf_is_a_depot_in_it():
    rows = app.build_depot_rows(_two_depots())
    assert [(row["key"], row["gap"]) for row in rows] == [("bot", 5.0), ("etf", 0.0), ("rank", -15.0)]
    assert app.depots_ahead(rows) == (1, 2)  # the ETF does not count as a strategy


def test_depots_level_with_the_etf_stay_separate_and_come_after_it():
    state = _state()
    keys = ("etf", "etf_new", "etf_brake", "etf_profit")
    _equity(state, {"2026-12-28": dict.fromkeys(keys, 100_000.0), "2026-12-30": dict.fromkeys(keys, 99_814.0)})
    rows = app.build_depot_rows(state)
    assert [row["key"] for row in rows] == ["etf", "etf_brake", "etf_profit"]
    assert app.depots_ahead(rows) == (0, 2)


def test_gap_matches_the_rounded_numbers_next_to_it():
    assert app._gap(0.22, -0.19) == 0.4  # +0,2 % and -0,2 % are shown
    assert str(app._gap(-0.04, 0.0)) == "0.0"  # never -0,0
    assert app._gap(None, 1.0) is None and app._points(None) == "–"


@pytest.mark.parametrize("days, text", [(0, "heute"), (1, "1 Tag"), (2, "2 Tagen"), (54, "8 Wochen"), (365, "12 Monaten"), (1095, "3,0 Jahren")])
def test_runtime_text(days, text):
    assert app.runtime_text(days) == text


@pytest.mark.parametrize("end, bot_end, expected", [
    ("2027-11-01", 110_000.0, "Noch läuft kein Depot 12 Monate"),  # 364 days
    ("2027-11-02", 110_000.0, "Punkte-Score ab 60 (+5,0 Punkte)"),  # 365 days
    ("2027-11-02", 101_000.0, "liegt keines vor dem ETF"),
])
def test_best_depot_needs_twelve_months(end, bot_end, expected):
    assert expected in app.best_depot_text(app.build_depot_rows(_two_depots(end, bot_end)))


def test_young_leader_is_not_called_the_best():
    state = _two_depots("2027-11-02")
    state["equity"].insert(1, {"day": "2027-10-29", "etf": 105_000.0, "rank_exit": 100_000.0})
    state["equity"][-1]["rank_exit"] = 150_000.0
    rows = app.build_depot_rows(state)
    assert rows[0]["key"] == "rank_exit" and "Punkte-Score ab 60" in app.best_depot_text(rows)


def test_gap_curve_starts_at_zero_for_every_depot():
    state = _two_depots()
    state["equity"].insert(1, {"day": "2026-11-16", "etf": 102_000.0, "bot": 100_000.0, "rank": 100_000.0, "rank_exit": 100_000.0})
    state["equity"][-1]["rank_exit"] = 100_000.0
    frame = app.build_gap_frame(state, ["bot", "rank_exit"])
    assert list(frame["Punkte-Score ab 60"]) == pytest.approx([0.0, -2.0, 5.0])
    assert list(frame["Rang-Score mit Score-Ausstieg"].dropna()) == pytest.approx([0.0, -(105 / 102 - 1) * 100])
    assert app.build_gap_frame(state, []).empty


# ── reasons ─────────────────────────────────────────────────────────────────

def _reason(trade, **portfolio):
    return app.trade_reason({"symbol": "SAP.DE", **trade}, portfolio, CFG)


def test_reason_names_place_and_stop_when_they_are_stored():
    assert _reason({"side": "Kauf", "reason": "Score 85.6", "place": 3}, rule="rank").startswith("Rang-Score 85,6. Platz 3 der Rangliste.")
    assert _reason({"side": "Kauf", "reason": "Score 24.4", "place": 7}, rule="buffer", ranking="quality").startswith("Qualität 24,4 von 25. Platz 7")
    text = _reason({"side": "Verkauf", "reason": "Stop-Loss", "stop": 85.0, "high": 100.0})
    assert text == "Stop-Loss: Die Aktie fiel auf den Stop-Kurs von 85,00 EUR. Höchststand seit dem Kauf war 100,00 EUR."
    london = app.trade_reason({"side": "Verkauf", "symbol": "HSBA.L", "reason": "Stop-Loss (Kurslücke, Verkauf zur Eröffnung)", "stop": 850.0, "high": 1000.0}, {}, CFG)
    assert "eröffnete unter dem Stop-Kurs von 850,00 Pence" in london
    assert _reason({"side": "Verkauf", "reason": "Nicht mehr unter den 50 besten (Verkauf zur Eröffnung)", "place": 61}) == "Nicht mehr unter den 50 besten, zuletzt Platz 61."


def test_reason_of_old_bookings_invents_nothing():
    for trade in ({"side": "Kauf", "reason": "Score 63"}, {"side": "Verkauf", "reason": "Stop-Loss"},
                  {"side": "Verkauf", "reason": "Nicht mehr unter den 50 besten (Verkauf zur Eröffnung)"}):
        text = _reason(trade)
        assert "Platz" not in text and "Höchststand" not in text and "None" not in text, text


def test_bot_stores_place_and_stop_with_new_bookings():
    state = _state()
    bot.step(state, _snapshot("2026-11-02", [_item("SAP.DE", 62), _item("ALV.DE", 61)]), {}, {}, _at("2026-11-02"))
    bars = {"SAP.DE": _bars([("2026-11-03", 100, 99, 104)]), "ALV.DE": _bars([("2026-11-03", 50, 40, 41)])}
    bot.step(state, None, bars, {}, _at("2026-11-03"))
    trades = state["portfolios"]["bot"]["trades"]
    assert {t["symbol"]: t["place"] for t in trades if t["side"] == "Kauf"} == {"SAP.DE": 1, "ALV.DE": 2}
    sale = next(t for t in trades if t["side"] == "Verkauf")
    assert sale["stop"] == pytest.approx(42.5) and sale["high"] == 50


def test_monthly_sale_names_the_place_when_the_list_reaches_that_far():
    pf = {**_state()["portfolios"]["points_monthly"], "rebalance_month": "2026-11", "pending": [], "cash": 0.0}
    pf["positions"] = [{"symbol": s, "sector": "X"} for s in ("S000.DE", "S024.DE", "GONE.DE")]
    items = [_item(f"S{i:03d}.DE", 80 - i) for i in range(30)]
    bot.rebalance_monthly(pf, _snapshot("2026-12-01", items), CFG, date(2026, 12, 1), {}, [])
    assert [p.get("exit_place") for p in pf["positions"]] == [None, 25, None]
    assert [bool(p.get("exit_day")) for p in pf["positions"]] == [False, True, True]


def test_equal_rounded_gaps_are_ordered_by_the_exact_ones_and_small_amounts_have_no_sign():
    rows = app.build_depot_rows(_two_depots(bot_end=108_160.0, rank_end=108_240.0))
    assert [row["key"] for row in rows] == ["rank", "bot", "etf"] and rows[0]["gap"] == rows[1]["gap"]
    assert app._euro(0.3, signed=True) == app._euro(-0.3, signed=True) == "0 €"
    assert _reason({"side": "Kauf", "reason": None}) == "Grund nicht gespeichert."


def test_places_count_all_stocks_of_the_ranking_also_the_blocked_ones():
    items = [_ranked(f"S{i:03d}", float(i)) for i in range(200)]
    items[199]["next_earnings"] = "2026-11-05"
    assert [c["place"] for c in bot.rank_candidates(_snapshot("2026-11-02", items), CFG, date(2026, 11, 2))] == [2, 3, 4]
    assert [c["place"] for c in bot.buffer_ranking(_snapshot("2026-11-02", items[:5]), "points", set())] == [1, 2, 3, 4, 5]


def test_order_from_before_the_change_has_no_place():
    state = _state()
    pf = state["portfolios"]["bot"]
    pf["pending"] = [{"symbol": "SAP.DE", "name": "SAP", "score": 62, "order_day": "2026-11-02", "reserved": 5000.0, "status": "open"}]
    pf["cash"] = 95_000.0
    bot.step(state, None, {"SAP.DE": _bars([("2026-11-03", 100, 99, 104)])}, {}, _at("2026-11-03"))
    assert "place" not in pf["trades"][0]


# ── page ────────────────────────────────────────────────────────────────────

def test_page_shows_every_booking_of_the_real_state():
    state = json.loads(REAL_STATE.read_text(encoding="utf-8"))
    cfg = {**CFG, **state["config"]}
    rules = {rule["Depot"]: rule for rule in app.build_depot_rule_rows(cfg)}
    rows = app.build_depot_rows(state)
    assert {row["key"] for row in rows} == {*state["portfolios"], "etf"}
    for row in rows:
        text = app.depot_html(state, row, cfg, 10.0, rules)
        count = 1 if row["key"] == "etf" else len(state["portfolios"][row["key"]]["trades"])
        if count > 3:
            assert f"Alle {count} Aktionen mit Begründung" in text
            full = text.split('<div class="sw-flt">')[1].split("</details>")[0]
            assert len(re.findall('class="sw-ev ', full)) == count
        assert "\n" not in text and not re.search(r"\b(None|nan)\b", text)  # a line break would end the HTML block
        assert text.count("<details") == text.count("</details>") and text.count("<div") == text.count("</div>")


def test_names_are_escaped():
    state = _two_depots()
    state["portfolios"]["bot"]["trades"] = [{"side": "Kauf", "symbol": "X", "name": "A&B <i>", "reason": "Score 62", "day": "2026-11-30", "value_eur": 1.0}]
    text = app._actions_html("bot", app.depot_actions(state, "bot", CFG)) + app.build_news_html(state)
    assert "<i>" not in text and text.count("A&amp;B &lt;i&gt;") == 2


def test_news_count_only_the_last_day():
    state = _two_depots()
    pf = state["portfolios"]["bot"]
    pf["trades"] = [{"side": "Kauf", "symbol": "OLD", "day": "2026-11-27"}, {"side": "Verkauf", "symbol": "NEW", "day": "2026-11-30"}]
    pf["pending"] = [{"symbol": "NEXT"}]
    text = app.build_news_html(state)
    assert "1 Verkauf, 1 Bestellung " in text and "OLD" not in text
    pf["trades"], pf["pending"] = [], []
    assert "keine Käufe oder Verkäufe" in app.build_news_html(state)


def test_note_when_the_etf_price_is_older():
    state = _state()
    state["portfolios"]["etf_brake"]["positions"] = [{"last_day": "2026-12-29"}]
    state["portfolios"]["bot"]["positions"] = [{"last_day": "2026-12-30"}]
    assert "ETF-Kurs ist vom 29.12." in app.etf_price_note(state)
    state["portfolios"]["etf_brake"]["positions"] = [{"last_day": "2026-12-30"}]
    assert app.etf_price_note(state) == ""


def test_start_page_counts_the_depots_ahead(monkeypatch):
    from streamlit.testing.v1 import AppTest

    summary = {"day": "2026-11-30", "items": 10, "fresh": 9, "top": [], "depots": app.build_depot_rows(_two_depots())}
    monkeypatch.setattr(app, "start_page_summary", lambda: summary)
    at = AppTest.from_string("import app\napp.render_start_page(None)\n", default_timeout=60).run()
    assert not at.exception
    assert {metric.label: metric.value for metric in at.metric}["Strategien vor dem ETF"] == "1 von 2"
    assert any("Noch läuft kein Depot 12 Monate" in caption.value for caption in at.caption)
