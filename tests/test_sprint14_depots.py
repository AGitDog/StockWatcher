"""Sprint 14: spread per region, depots with buffer, depots that only trade the ETF, average of the stock list."""
import copy
import json
import math
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

import paper_bot as bot
from tests.test_paper_bot import _at, _bars, _item, _snapshot, _state

ETF = bot.ETF_SYMBOL
ONE = {f"EUR{c}=X": _bars([("2026-01-02", 1.0, 1.0, 1.0)]) for c in ("USD", "GBP", "JPY", "CAD")}


def _day(offset, start="2026-11-02"):
    """Trading day ``offset`` after Monday, 2 November 2026."""
    return (pd.Timestamp(start) + pd.offsets.BDay(offset)).date().isoformat()


# ── costs ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("symbol, price, cost", [
    ("AAPL", 1.0, 0.002), ("SAP.DE", 1.0, 0.002), ("NESN.SW", 1.0, 0.002),
    ("7203.T", 0.01, 0.006), ("SHOP.TO", 1.0, 0.006), ("RELIANCE.NS", 1.0, 0.006), ("BHP.AX", 1.0, 0.006),
    ("HSBA.L", 100.0, 0.002 + 0.005),
])
def test_round_trip_at_the_same_price_costs_the_spread_of_the_region(symbol, price, cost):
    cfg = {**bot.DEFAULT_CONFIG}
    fx = {f"EUR{c}=X": ONE["EURUSD=X"] for c in ("USD", "GBP", "JPY", "CAD", "INR", "AUD", "CHF")}
    pf = {"use_stop": False, "cash": 95_000.0, "trades": [], "cooldown": {}}
    bar = [(date(2026, 11, 3), pd.Series({"Open": price, "Low": price, "Close": price}))]
    position = bot.fill_pending(pf, {"symbol": symbol, "score": 1, "reserved": 5000.0}, bar, fx, cfg)
    assert 0 < position["cost_eur"] <= 5000
    assert bot._sell(pf, position, date(2026, 11, 4), price, "x", fx, cfg)
    quoted = position["shares"] * price / (100 if symbol.endswith(".L") else 1)
    assert (100_000 - pf["cash"]) / quoted == pytest.approx(cost, abs=1e-4)


def test_real_state_keeps_every_booking_when_it_switches_to_the_spread(tmp_path):
    source = Path(__file__).resolve().parent.parent / "bot_depot" / "state.json"
    state = json.loads(source.read_text(encoding="utf-8"))
    for key in ("compare", "basket"):  # also valid once the nightly run has switched the real file
        state.pop(key, None)
    for key in list(state["portfolios"]):
        if key not in ("bot", "points_monthly", "rank", "rank_regime", "rank_exit"):
            del state["portfolios"][key]
    for key in ("spread_low", "spread_high", "costs_since"):
        state["config"].pop(key, None)
    state["config"].update({"fee": 1.0, "stop_slippage": 0.005})
    before = copy.deepcopy(state)
    now = _at("2035-01-02")
    added = bot.ensure_portfolios(state, now)
    assert len(added) == 7 and len(state["portfolios"]) == 12
    assert state["config"]["fee"] == 0 and state["config"]["stop_slippage"] == 0
    assert state["config"]["costs_since"] == "2035-01-02" == state["compare"]["started"]
    for key, portfolio in before["portfolios"].items():
        assert state["portfolios"][key] == portfolio, key
    assert state["equity"] == before["equity"] and state["etf"] == before["etf"]
    # a run without new prices books nothing in the old depots; the second run of the day changes nothing at all
    decided = {key: pf["last_decision"] for key, pf in before["portfolios"].items()}
    bot.step(state, None, {}, {}, now)
    for key, portfolio in before["portfolios"].items():
        assert state["portfolios"][key]["trades"][:len(portfolio["trades"])] == portfolio["trades"], key
        assert state["portfolios"][key]["cash"] >= portfolio["cash"] and decided[key]
    once = json.dumps(state, default=str)
    assert bot.ensure_portfolios(state, now) == []
    bot.step(state, None, {}, {}, now)
    assert json.dumps(state, default=str) == once


# ── depots with buffer ──────────────────────────────────────────────────────

def _scored(symbol, points, rank, quality=None, sector=None, **extra):
    return _item(symbol, points, brodel_score_v3=rank, sector=sector or symbol,
                 signal_breakdown_v3={"Qualitaet": rank / 4 if quality is None else quality}, **extra)


def _many(count=60, **extra):
    """S00 is the best stock in every ranking; each one is a sector of its own, all in EUR."""
    return [_scored(f"S{i:02d}.DE", 80 - i, 99.0 - i, **extra) for i in range(count)]


def test_new_depots_order_twenty_stocks_at_most_five_per_sector():
    items = _many(60)
    for item in items[:30]:
        item["sector"] = "Technology"
    items += [_scored("^GDAXI", 99, 99.9), _scored("PIN.DE", 98, 99.8, price_pinned=True)]
    state = _state()
    bot.step(state, _snapshot("2026-11-02", items), {}, {}, _at("2026-11-02"))
    for key in ("points_buffer", "quality_buffer", "both_buffer"):
        pending = state["portfolios"][key]["pending"]
        assert [o["symbol"] for o in pending] == [f"S{i:02d}.DE" for i in [*range(5), *range(30, 45)]], key
        assert sum(o["reserved"] for o in pending) == 100_000


def _held_state(items):
    """State whose buffer depots hold S00 to S19 since 3 November."""
    state = _state()
    bot.step(state, _snapshot("2026-11-02", items), {}, {}, _at("2026-11-02"))
    bars = {i["symbol"]: _bars([(_day(n), 100, 100, 100) for n in range(1, 4)]) for i in items}
    bot.step(state, None, bars, {}, _at("2026-11-03"))
    assert len(state["portfolios"]["points_buffer"]["positions"]) == 20
    return state, bars


@pytest.mark.parametrize("ahead, sold", [(49, False), (50, True)])
def test_place_fifty_is_kept_and_place_fifty_one_is_sold_and_replaced_a_day_later(ahead, sold):
    items = _many(60)
    state, bars = _held_state(items)
    pf = state["portfolios"]["points_buffer"]
    order = [i for i in items if i["symbol"] != "S00.DE"]
    order.insert(ahead, items[0])
    new = [{**item, "brodel_score": 80 - n, "brodel_score_v2": 80 - n} for n, item in enumerate(order)]
    bot.step(state, _snapshot("2026-11-04", new), bars, {}, _at("2026-11-04"))
    position = next(p for p in pf["positions"] if p["symbol"] == "S00.DE")
    assert bool(position.get("exit_day")) is sold
    assert pf["pending"] == []  # the replacement needs the freed cash
    bot.step(state, _snapshot("2026-11-05", new), bars, {}, _at("2026-11-05"))
    assert ("S00.DE" in {p["symbol"] for p in pf["positions"]}) is not sold
    assert [o["symbol"] for o in pf["pending"]] == (["S20.DE"] if sold else [])
    if sold:
        assert "50 besten" in pf["trades"][-1]["reason"]
        assert pf["cash"] == pytest.approx(0, abs=0.02) or pf["pending"][0]["reserved"] > 4900


@pytest.mark.parametrize("missing, orders", [(11, 0), (10, 20)])
def test_no_orders_and_no_rank_sales_below_ninety_percent_fresh_data(missing, orders):
    items = _many(100)
    for item in items[-missing:]:
        item["data_missing"] = True
    state = _state()
    bot.step(state, _snapshot("2026-11-02", items), {}, {}, _at("2026-11-02"))
    for key in ("points_buffer", "quality_buffer", "both_buffer"):
        assert len(state["portfolios"][key]["pending"]) == orders, key


def test_no_rank_sales_below_ninety_percent_and_missing_stocks_are_held():
    items = _many(60)
    state, bars = _held_state(items)
    worst = [{**i, "brodel_score": -5, "brodel_score_v2": -5} if i["symbol"] == "S00.DE" else dict(i) for i in items]
    thin = [({**i, "data_missing": True} if n >= 50 else i) for n, i in enumerate(worst)]
    bot.step(state, _snapshot("2026-11-04", thin), bars, {}, _at("2026-11-04"))
    held = state["portfolios"]["points_buffer"]["positions"]
    assert not any(p.get("exit_day") for p in held)
    gone = [({**i, "data_missing": True} if i["symbol"] == "S00.DE" else i) for i in worst]
    bot.step(state, _snapshot("2026-11-05", gone), bars, {}, _at("2026-11-05"))
    assert not any(p.get("exit_day") for p in held)


def test_quality_and_both_wait_for_the_rank_score():
    items = _many(100)
    for item in items[-11:]:
        item["brodel_score_v3"] = None
    state = _state()
    bot.step(state, _snapshot("2026-11-02", items), {}, {}, _at("2026-11-02"))
    counts = {key: len(state["portfolios"][key]["pending"]) for key in ("points_buffer", "quality_buffer", "both_buffer")}
    assert counts == {"points_buffer": 20, "quality_buffer": 0, "both_buffer": 0}


def test_rankings_use_their_own_value_and_break_ties():
    items = [_scored("A", 10, 90.0, quality=5.0), _scored("B", 30, 50.0, quality=20.0), _scored("C", 20, 70.0, quality=20.0),
             _scored("D", 30, 50.0, quality=1.0)]

    def order(kind):
        return [c["symbol"] for c in bot.buffer_ranking(_snapshot("2026-11-02", items), kind, set())]

    assert order("points") == ["B", "D", "C", "A"]  # equal points and equal Rang-Score: the symbol decides
    assert order("quality") == ["C", "B", "A", "D"]  # equal quality: the higher Rang-Score first
    # percentile ranks points/rank: A 25/100, B 87.5/37.5, C 50/75, D 87.5/37.5 -> all 62.5
    assert order("both") == ["A", "C", "B", "D"]


def test_every_company_only_once_and_the_held_listing_counts():
    items = [_scored("ASML", 60, 90.0), _scored("ASML.AS", 59, 89.0), _scored("MRK", 58, 88.0), _scored("MRK.DE", 57, 87.0)]
    snap = _snapshot("2026-11-02", items)
    assert [c["symbol"] for c in bot.buffer_ranking(snap, "points", set())] == ["ASML", "MRK", "MRK.DE"]
    assert [c["symbol"] for c in bot.buffer_ranking(snap, "points", {"ASML.AS"})] == ["ASML.AS", "MRK", "MRK.DE"]
    items[1]["data_missing"] = True  # held, but without data today: the other listing stays blocked
    assert [c["symbol"] for c in bot.buffer_ranking(snap, "points", {"ASML.AS"})] == ["MRK", "MRK.DE"]


def test_tokyo_lot_too_dear_and_orders_without_a_price_do_not_loop():
    items = _many(60)
    items[0] = _scored("9983.T", 80, 99.0, last_close=86_000.0)  # known price: skipped when ordering
    items[1] = _scored("7974.T", 79, 98.0)                       # too dear only at the open
    items[2] = _scored("GONE.DE", 78, 97.0)                      # never gets a price
    state = _state()
    bot.step(state, _snapshot("2026-11-02", items), {}, ONE, _at("2026-11-02"))
    pf = state["portfolios"]["points_buffer"]
    symbols = [o["symbol"] for o in pf["pending"]]
    assert "9983.T" not in symbols and symbols[:2] == ["7974.T", "GONE.DE"] and len(symbols) == 20
    bars = {i["symbol"]: _bars([(_day(n), 100, 100, 100) for n in range(1, 12)]) for i in items if i["symbol"] != "GONE.DE"}
    bars["7974.T"] = _bars([(_day(n), 9000, 9000, 9000) for n in range(1, 12)])
    ordered = []
    for n in range(1, 12):
        bot.step(state, _snapshot(_day(n), items), bars, ONE, _at(_day(n)))
        ordered += [o["symbol"] for o in pf["pending"] if o["order_day"] == _day(n)]
    assert "7974.T" not in ordered and "GONE.DE" not in ordered
    assert sum(t["side"] == "Storniert" for t in pf["trades"]) == 2
    assert len(pf["positions"]) == 20 and pf["cash"] >= 0


def test_held_takeover_target_leaves_the_buffer_depot():
    items = _many(60)
    state, bars = _held_state(items)
    pinned = [{**i, "price_pinned": i["symbol"] == "S03.DE"} for i in items]
    bot.step(state, _snapshot("2026-11-04", pinned), bars, {}, _at("2026-11-04"))
    assert [p["symbol"] for p in state["portfolios"]["points_buffer"]["positions"] if p.get("exit_day")] == ["S03.DE"]


def test_buffer_depots_have_no_stop_and_may_buy_back_at_once():
    items = _many(60)
    state, bars = _held_state(items)
    crash = {**bars, "S05.DE": _bars([(_day(1), 100, 100, 100), (_day(2), 40, 30, 35)])}
    bot.step(state, _snapshot("2026-11-04", items), crash, {}, _at("2026-11-04"))
    pf = state["portfolios"]["points_buffer"]
    assert "S05.DE" in {p["symbol"] for p in pf["positions"]}
    pf["positions"] = [p for p in pf["positions"] if p["symbol"] != "S05.DE"]
    pf["cooldown"]["S05.DE"], pf["cash"] = _day(2), 5_000.0  # sold yesterday
    bot.step(state, _snapshot("2026-11-05", items), crash, {}, _at("2026-11-05"))
    assert [o["symbol"] for o in pf["pending"]] == ["S05.DE"]


# ── depots that only trade the ETF ──────────────────────────────────────────

CFG = {**bot.DEFAULT_CONFIG}


def _etf_depot(strategy):
    return bot._new_portfolio(f"etf_{strategy}", CFG, "2026-11-02")


def _walk(pf, prices, start="2026-11-02", runs=None, splits=None):
    """Run the depot once per trading day over (open, close) pairs; ``runs`` limits the days that really ran."""
    days = [d.date() for d in pd.bdate_range(start, periods=len(prices))]
    frame = _bars([(d.isoformat(), o, min(o, c), c) for d, (o, c) in zip(days, prices)])
    if splits:
        frame["Stock Splits"] = [splits.get(i, 0.0) for i in range(len(prices))]
    for n, day in enumerate(days):
        if runs is None or n in runs:
            bot.step_etf_depot(pf, ETF, frame, CFG, day, day)
    return frame


def _sides(pf):
    return [(t["side"], t["day"]) for t in pf["trades"]]


@pytest.mark.parametrize("close, order", [(90.01, None), (90.0, "Verkauf")])
def test_brake_sells_exactly_ten_percent_below_the_high(close, order):
    pf = _etf_depot("brake")
    _walk(pf, [(80, 80), (90, 95), (96, 100), (95, close)])
    assert pf["trades"][0]["price"] == 90 and pf["cash"] == 0
    assert (pf["order"] or {}).get("side") == order


@pytest.mark.parametrize("close, order", [(87.99, None), (88.0, "Kauf")])
def test_brake_buys_back_exactly_ten_percent_above_the_low(close, order):
    pf = _etf_depot("brake")
    _walk(pf, [(100, 100), (100, 100), (90, 89), (88, 85), (84, 80), (82, close)])
    assert _sides(pf) == [("Kauf", _day(1)), ("Verkauf", _day(3))]
    assert pf["trades"][1]["price"] == 88  # the open after the signal, not the close that gave it
    assert pf["positions"] == [] and pf["cash"] > 0
    assert (pf["order"] or {}).get("side") == order


@pytest.mark.parametrize("close, order", [(104.99, None), (105.0, "Verkauf")])
def test_profit_sells_exactly_five_percent_above_the_buying_price(close, order):
    pf = _etf_depot("profit")
    _walk(pf, [(90, 90), (100, 101), (101, close)])
    assert (pf["order"] or {}).get("side") == order


@pytest.mark.parametrize("close, order", [(116.41, None), (116.4, "Kauf")])
def test_profit_buys_back_exactly_three_percent_below_the_high_and_stays_out_of_a_rally(close, order):
    pf = _etf_depot("profit")
    _walk(pf, [(100, 100), (100, 106), (107, 110), (112, 115), (118, 120), (119, close)])
    assert _sides(pf) == [("Kauf", _day(1)), ("Verkauf", _day(2))]
    assert (pf["order"] or {}).get("side") == order


def test_a_depot_is_always_fully_invested_or_fully_in_cash():
    pf = _etf_depot("profit")
    _walk(pf, [(100, 100), (100, 106), (106, 106), (103, 102), (102, 102)])
    assert [side for side, _ in _sides(pf)] == ["Kauf", "Verkauf", "Kauf"]
    assert pf["cash"] == 0 and len(pf["positions"]) == 1
    # 100,000 x 106/100 x 102/102, three times half the spread
    value = pf["positions"][0]["shares"] * 102
    assert value == pytest.approx(100_000 * 1.06 / 1.001 * 0.999 / 1.001 * 102 / 102, rel=1e-6)


def _flat(count, last):
    return [(100, 100)] * (count - 1) + [(100, last)]


@pytest.mark.parametrize("last, order", [(100.0, None), (100.5, "Kauf"), (99.5, None)])
def test_day_line_starts_invested_only_above_the_line(last, order):
    pf = _etf_depot("days")
    frame = _walk(pf, _flat(200, last), start="2026-01-26", runs=set())
    day = frame.index[-1].date()
    bot.step_etf_depot(pf, ETF, frame, CFG, day, day)
    assert (pf.get("order") or {}).get("side") == order


@pytest.mark.parametrize("last, order", [(100.0, None), (99.0, "Verkauf"), (101.0, None)])
def test_day_line_sells_below_but_not_on_the_line(last, order):
    pf = _etf_depot("days")
    _walk(pf, _flat(200, last), start="2026-01-26", runs=set())
    invested = _etf_depot("days")
    invested["cash"] = 0.0
    invested["positions"] = [{**bot._etf_track(ETF, date(2026, 1, 26), 100.0, 100.0), "shares": 1000.0, "cost_eur": 100_100.0, "entry_day": "2026-01-26"}]
    frame = _walk(_etf_depot("days"), _flat(200, last), start="2026-01-26", runs=set())
    day = frame.index[-1].date()
    bot.step_etf_depot(invested, ETF, frame, CFG, day, day)
    assert (invested.get("order") or {}).get("side") == order


def test_lines_without_enough_history_give_no_signal():
    for strategy in ("days", "months"):
        pf = _etf_depot(strategy)
        _walk(pf, _flat(150, 130.0), start="2026-04-06")
        assert pf.get("order") is None and pf["trades"] == [] and pf["cash"] == 100_000, strategy


def _month_frame(closes_by_month, last_day):
    days = pd.bdate_range("2026-01-01", last_day)
    return _bars([(d.date().isoformat(), 100, 100, closes_by_month.get(d.month, 100.0)) for d in days])


def test_month_line_waits_for_the_new_month_and_judges_every_month_once():
    pf = _etf_depot("months")

    def run(day, closes):
        when = date.fromisoformat(day)
        return bot.step_etf_depot(pf, ETF, _month_frame(closes, day), CFG, when, when)

    closes = {10: 110.0, 11: 80.0}
    assert run("2026-11-02", closes)["side"] == "Kauf"  # October closed above its line
    assert pf["month_checked"] == "2026-10"
    assert run("2026-11-03", closes) is None and pf["positions"]
    assert run("2026-11-30", closes) is None  # November is only complete with the first price of December
    order = run("2026-12-01", closes)
    assert order["side"] == "Verkauf" and order["day"] == "2026-12-01"
    run("2026-12-02", closes)
    assert pf["positions"] == [] and pf["month_checked"] == "2026-11"
    assert run("2026-12-03", {**closes, 12: 200.0}) is None  # high daily prices do not matter within the month


def test_second_run_of_a_day_and_a_holiday_change_nothing():
    pf = _etf_depot("brake")
    prices = [(100, 100), (100, 100), (90, 89), (88, 85)]
    frame = _walk(pf, prices, runs={0, 1, 2})
    before = copy.deepcopy(pf)
    day = date.fromisoformat(_day(2))
    assert bot.step_etf_depot(pf, ETF, frame, CFG, day, day) is None and pf == before
    holiday = frame.iloc[:3]  # next night without a new ETF price
    later = date.fromisoformat(_day(3))
    assert bot.step_etf_depot(pf, ETF, holiday, CFG, later, later) is None and pf == before
    assert pf["order"]["side"] == "Verkauf"


def test_missed_runs_count_for_highs_but_never_trade_in_the_past():
    pf = _etf_depot("brake")
    # the high of 130 and the fall to 100 happen while no run takes place
    _walk(pf, [(100, 100), (100, 100), (125, 130), (120, 112), (110, 117), (90, 90)], runs={0, 1, 4})
    assert _sides(pf) == [("Kauf", _day(1))]  # nothing booked for the missed days
    assert pf["positions"][0]["high_close"] == 130
    assert pf["order"]["side"] == "Verkauf" and pf["order"]["day"] == _day(4)


def test_open_order_waits_longer_than_a_week_without_a_second_one():
    pf = _etf_depot("profit")
    first = date(2026, 11, 2)
    for n in range(12):
        bot.step_etf_depot(pf, ETF, None, CFG, first + timedelta(days=n), first + timedelta(days=n))
    assert pf["order"]["day"] == "2026-11-02" and pf["trades"] == [] and pf["cash"] == 100_000


@pytest.mark.parametrize("strategy", ["brake", "profit"])
def test_split_gives_no_signal_invested_or_in_cash(strategy):
    """Yahoo restates every earlier price on the split day, so the stored values must follow."""
    invested = _etf_depot(strategy)
    old = [(100, 100), (100, 100), (101, 101), (102, 102)]
    _walk(invested, old, runs={0, 1, 2, 3})
    shares = invested["positions"][0]["shares"]
    halved = [(o / 2, c / 2) for o, c in old] + [(51, 51)]
    _walk(invested, halved, runs={4}, splits={4: 2.0})
    assert invested["order"] is None and invested["positions"][0]["shares"] == pytest.approx(2 * shares, rel=1e-6)

    cash = _etf_depot(strategy)
    down = [(100, 100), (100, 100), (90, 89), (89, 89), (89, 89)] if strategy == "brake" else [(100, 100), (100, 106), (106, 106), (106, 106), (106, 106)]
    _walk(cash, down, runs=set(range(5)))
    assert cash["positions"] == [] and cash["order"] is None
    after = [(o / 2, c / 2) for o, c in down] + [(down[-1][1] / 2,) * 2]
    _walk(cash, after, runs={5}, splits={5: 2.0})
    assert cash["order"] is None and cash["watch"]["high_close"] == pytest.approx(down[-1][1] / 2)


def test_lines_survive_a_split_without_restated_prices():
    frame = _bars([(d.date().isoformat(), c, c, c) for d, c in zip(pd.bdate_range("2026-01-26", periods=201), [100.0] * 200 + [50.5])])
    frame["Stock Splits"] = [0.0] * 200 + [2.0]
    closes = bot._closes(bot._restated(frame), date(2027, 1, 1))
    assert closes.iloc[0] == 50 and closes.iloc[-1] == 50.5


@pytest.mark.parametrize("restated", [True, False])
def test_buy_and_split_within_missed_runs(restated):
    """Order on Monday, filled on Tuesday, 2:1 split on Wednesday, next run on Thursday: no loss, no false exit."""
    factor = 0.5 if restated else 1.0
    rows = [(_day(0), 100 * factor), (_day(1), 100 * factor), (_day(2), 51.0), (_day(3), 51.5)]
    frame = _bars([(d, c, c, c) for d, c in rows])
    frame["Stock Splits"] = [0.0, 0.0, 2.0, 0.0]
    state = _state()
    bot.step(state, None, {ETF: frame.iloc[:1]}, {}, _at(_day(0)))
    for n in (3, 4):  # the later run must not split again
        full = pd.concat([frame, _bars([(_day(4), 51.5, 51.5, 51.5)]).assign(**{"Stock Splits": 0.0})]) if n == 4 else frame
        bot.step(state, None, {ETF: full}, {}, _at(_day(n)))
        last = state["equity"][-1]
        assert last["etf_brake"] == pytest.approx(100_000 / 1.001 * 103 / 100, abs=0.05), n
        assert last["etf_new"] == pytest.approx(last["etf_brake"], abs=0.02)
        assert state["portfolios"]["etf_brake"]["order"] is None


def test_split_listed_on_a_day_without_a_price_is_not_lost():
    pf = _etf_depot("brake")
    _walk(pf, [(100, 100), (100, 100), (100, 100)], runs={0, 1, 2})
    shares = pf["positions"][0]["shares"]
    _walk(pf, [(100, 100), (100, 100), (100, 100), (0, 0), (50, 50)], runs={4}, splits={3: 2.0})
    assert pf["positions"][0]["shares"] == pytest.approx(2 * shares, rel=1e-6) and pf["order"] is None


def test_zero_prices_are_no_prices():
    pf = _etf_depot("brake")
    _walk(pf, [(100, 100), (0, 100), (100, 0), (100, 101)])
    assert [(t["side"], t["day"], t["price"]) for t in pf["trades"]] == [("Kauf", _day(3), 100.0)] and pf["order"] is None


def test_etf_depot_without_a_signal_equals_the_etf_of_the_common_comparison():
    state = _state()
    history = [(d.date().isoformat(), 90 + i * 0.05, 90 + i * 0.05, 90 + i * 0.05) for i, d in enumerate(pd.bdate_range(end="2026-11-02", periods=260))]
    bars = {ETF: _bars(history + [(_day(1), 103.1, 102, 103.7), (_day(2), 104, 103, 104.9)])}
    for n in range(3):
        bot.step(state, None, bars, {}, _at(_day(n)))
    last = state["equity"][-1]
    for key in ("etf_brake", "etf_profit", "etf_months", "etf_days"):
        assert last[key] == last["etf_new"], key
    assert last["etf_new"] == pytest.approx(100_000 / 1.001 * 104.9 / 103.1, abs=0.01)
    assert last["etf"] > last["etf_new"]  # the old benchmark never paid a spread


# ── average of the stock list ───────────────────────────────────────────────

def _basket_run(state, day, prices, **extra):
    items = [_item(s, 1, last_close=p, **(extra.get(s, {}))) for s, p in prices.items()]
    bot.step(state, _snapshot(day, items), {}, ONE, _at(day))
    return state["basket"]["last_value"]


def test_basket_is_equal_weighted_and_keeps_a_real_crash():
    state = _state()
    assert _basket_run(state, "2026-11-02", {"A.DE": 100.0, "B.DE": 10.0, "^GDAXI": 5.0}) == 100_000
    assert set(state["basket"]["members"]) == {"A.DE", "B.DE"}
    assert _basket_run(state, "2026-11-03", {"A.DE": 110.0, "B.DE": 10.0}) == pytest.approx(105_000)
    assert _basket_run(state, "2026-11-04", {"A.DE": 110.0, "B.DE": 1.0}) == pytest.approx(60_000)
    assert _basket_run(state, "2026-11-04", {"A.DE": 500.0, "B.DE": 1.0}) == pytest.approx(60_000)  # same day again


def test_basket_ignores_a_split_and_a_day_without_a_price():
    state = _state()
    _basket_run(state, "2026-11-02", {"A.DE": 100.0, "B.DE": 10.0})
    split = {"split_bars": [["2026-10-30", 49.0, 50.0, 0.0], ["2026-11-02", 50.0, 50.0, 0.0], ["2026-11-03", 50.0, 51.0, 2.0]]}
    assert _basket_run(state, "2026-11-03", {"A.DE": 51.0, "B.DE": 10.0}, **{"A.DE": split}) == pytest.approx(101_000)
    split["split_bars"].append(["2026-11-04", 51.0, 51.0, 0.0])  # still listed the next day: not applied twice
    assert _basket_run(state, "2026-11-04", {"A.DE": 51.0, "B.DE": 10.0}, **{"A.DE": split}) == pytest.approx(101_000)
    assert _basket_run(state, "2026-11-05", {"A.DE": 1.0, "B.DE": 10.0}, **{"A.DE": {"data_missing": True}}) == pytest.approx(101_000)


def test_basket_split_without_exchange_rate_and_after_a_holiday():
    state = _state()
    _basket_run(state, "2026-11-02", {"AAPL": 100.0, "B.DE": 10.0})
    bars = [["2026-11-02", 50.0, 50.0, 0.0], ["2026-11-04", 50.0, 50.0, 2.0]]
    items = [_item("AAPL", 1, last_close=50.0, split_bars=bars), _item("B.DE", 1, last_close=10.0)]
    bot.step(state, _snapshot("2026-11-04", items), {}, {}, _at("2026-11-04"))  # no rates at all
    assert state["basket"]["last_value"] == pytest.approx(100_000)

    state = _state()
    _basket_run(state, "2026-11-02", {"AAPL": 100.0, "B.DE": 10.0})
    _basket_run(state, "2026-11-03", {"AAPL": 100.0, "B.DE": 10.0})  # US holiday: yesterday's price again
    spin_off = {"split_bars": [["2026-11-02", 100.0, 100.0, 0.0], ["2026-11-04", 100.0, 100.0, 1.5]]}  # listed, but the price never moved
    assert _basket_run(state, "2026-11-04", {"AAPL": 100.0, "B.DE": 10.0}, **{"AAPL": spin_off}) == pytest.approx(100_000)


def test_basket_is_evened_out_once_a_month_and_only_with_enough_data():
    state = _state()
    prices = {f"S{i}.DE": 100.0 for i in range(10)}
    _basket_run(state, "2026-11-02", prices)
    prices["S0.DE"] = 200.0
    assert _basket_run(state, "2026-11-30", prices) == pytest.approx(110_000)
    missing = {s: {"data_missing": True} for s in ("S8.DE", "S9.DE")}
    _basket_run(state, "2026-12-01", prices, **missing)
    assert state["basket"]["month"] == "2026-11"  # 80 % are not enough
    _basket_run(state, "2026-12-02", {**prices, "NEW.DE": 7.0}, **{"S9.DE": {"data_missing": True}})
    members = state["basket"]["members"]
    assert state["basket"]["month"] == "2026-12" and state["basket"]["last_value"] == pytest.approx(110_000)
    assert "NEW.DE" in members and "S9.DE" in members
    assert {round(m["u"] * m["e"], 2) for m in members.values()} == {10_000.0}


def test_basket_waits_when_exchange_rates_are_missing():
    state = _state()
    items = [_item("AAPL", 1, last_close=100.0), _item("SAP.DE", 1, last_close=100.0)]
    bot.step(state, _snapshot("2026-11-02", items), {}, {}, _at("2026-11-02"))
    assert state["basket"]["members"] == {} and state["basket"]["last_value"] == 100_000


def test_split_bars_are_stored_only_after_a_recent_split():
    from stock_agent import recent_split_bars

    index = pd.bdate_range("2026-09-01", periods=60)
    frame = pd.DataFrame({"Open": 10.0, "Close": 11.0, "Stock Splits": 0.0}, index=index)
    assert recent_split_bars(frame) is None and recent_split_bars(None) is None
    frame.iloc[-3, 2] = 8.0
    rows = recent_split_bars(frame)
    assert len(rows) == 30 and rows[-3] == [index[-3].date().isoformat(), 10.0, 11.0, 8.0]
    frame["Stock Splits"] = 0.0
    frame.iloc[5, 2] = 8.0  # older than 30 trading days
    assert recent_split_bars(frame) is None


def test_run_loads_rates_for_every_currency_of_the_list(tmp_path):
    seen = []

    def loader(symbols, start):
        seen.extend(symbols)
        return {}

    items = [_item(s, 1, last_close=1.0) for s in ("AAPL", "HSBA.L", "RELIANCE.NS", "SHOP.TO")]
    bot.run(_at("2026-11-02"), tmp_path / "state.json", loader, snapshot=_snapshot("2026-11-02", items))
    assert {"EURUSD=X", "EURGBP=X", "EURINR=X", "EURCAD=X", "EURJPY=X"} <= set(seen)
    assert not math.isnan(bot.load_state(tmp_path / "state.json")["equity"][-1]["basket"])


# ── app ─────────────────────────────────────────────────────────────────────

def _app_state():
    """Five equity days, the new depots since 4 November."""
    state = _state()
    for key in list(state["portfolios"]):
        if state["portfolios"][key].get("rule") in ("buffer", "etf"):
            state["portfolios"][key]["started"] = "2026-11-04"
    old = {"bot": 100_000.0, "rank": 100_000.0, "rank_regime": 100_000.0, "rank_exit": 100_000.0, "points_monthly": 100_000.0}
    new = ("points_buffer", "quality_buffer", "both_buffer", "etf_brake", "etf_profit", "etf_months", "etf_days", "etf_new", "basket")
    values = [(100_000, 1.0), (110_000, 1.0), (99_000, 0.9), (104_500, 1.02)]
    state["equity"] = [{"day": "2026-11-03", "etf": 100_000.0, **old}]
    for day, (bot_value, factor) in zip(("2026-11-04", "2026-11-05", "2026-11-06", "2026-11-09"), values):
        state["equity"].append({"day": day, "etf": 105_000.0 * factor, **old, "bot": float(bot_value), **{key: 100_000.0 * factor for key in new}})
    state["last_run"] = "2026-11-09T22:45:00Z"
    return state


def test_common_comparison_covers_the_same_days_for_all_depots():
    import app

    state = _app_state()
    state["portfolios"]["bot"]["trades"] = [{"side": "Verkauf", "day": "2026-11-03", "value_eur": 9e9, "symbol": "X"},
                                            {"side": "Verkauf", "day": "2026-11-05", "value_eur": 10_337.5, "symbol": "X"}]
    rows = {row["Depot"]: row for row in app.build_common_comparison_rows(state)}
    assert list(rows) == list(app.BOT_SERIES.values())
    points = rows["Punkte-Score ab 60"]
    assert points["Rendite"] == "+4,5 %" and points["Abstand zum ETF"] == "+2,5 Pkt."
    assert points["Größter Rückgang"] == "-10,0 %" and points["Umschlag"] == "10 %"  # sales before the start do not count
    assert rows["MSCI World ETF"]["Rendite"] == "+2,0 %" and rows["MSCI World ETF"]["Gruppe"] == "Maßstab"
    assert rows["ETF mit Absturzbremse"]["Gruppe"] == "Nur ETF" and rows["ETF mit Absturzbremse"]["Bestand"] == "in bar"
    assert rows["Rang-Score mit Kaufpause"]["Hinweis"] == "Sonderregel noch nicht aktiv"
    state["portfolios"]["rank_regime"]["paused_days"] = 1
    assert {r["Depot"]: r for r in app.build_common_comparison_rows(state)}["Rang-Score mit Kaufpause"]["Hinweis"] == ""


def test_new_depots_show_only_one_etf_return_for_the_same_days():
    import app

    state = _app_state()
    common = {row["Depot"]: row for row in app.build_common_comparison_rows(state)}
    own = {row["Depot"]: row for row in app.build_depot_status_rows(state)}
    assert own["Punkte-Score mit Puffer"]["ETF im selben Zeitraum"] == common["MSCI World ETF"]["Rendite"]
    assert own["Punkte-Score ab 60"]["ETF im selben Zeitraum"] == "+7,1 %"  # older start, older series


def test_rules_name_the_costs_and_the_day_of_the_change():
    import app

    text = " ".join(row["Regel"] for row in app.build_common_rule_rows({**bot.DEFAULT_CONFIG, "costs_since": "2026-12-29"}))
    for term in ("0,2 % für USA und Europa", "0,6 % für Japan", "0,5 % Stempelsteuer", "29.12.2026", "Keine Ordergebühr"):
        assert term in text, term
    rows = {row["Depot"]: row for row in app.build_depot_rule_rows(bot.DEFAULT_CONFIG)}
    assert "besten 50" in rows["Qualität mit Puffer"]["Verkauft"] and "bleibt das Geld in bar" in rows["ETF mit Gewinnmitnahme"]["Wozu"]


def test_etf_status_lines_tell_state_order_and_limit():
    import app

    pf = _etf_depot("profit")
    _walk(pf, [(100, 100), (100, 101)])
    assert app._etf_state(pf) == "investiert" and "ab 105,00 €" in app._etf_status_line(pf, CFG)
    _walk(pf, [(100, 100), (100, 101), (101, 106)], runs={2})
    assert app._etf_state(pf) == "investiert, Verkauf bestellt" and "Verkauf bestellt" in app._etf_status_line(pf, CFG)
    _walk(pf, [(100, 100), (100, 101), (101, 106), (106, 107)], runs={3})
    assert app._etf_state(pf) == "in bar" and "bis 103,79 €" in app._etf_status_line(pf, CFG)


def test_line_depot_that_starts_in_cash_is_measured_from_the_start():
    import app

    state = _app_state()
    depot = state["portfolios"]["etf_days"]
    assert app._depot_note(state, "etf_days") == "Noch kein Ausstieg"
    _walk(depot, _flat(200, 90.0), start="2026-01-26", runs={199})  # below its line: stays out
    assert depot["trades"] == [] and app._depot_note(state, "etf_days") == ""
    _walk(depot, _flat(200, 90.0) + [(120, 120), (121, 121)], start="2026-01-26", runs={200})
    assert depot["order"]["side"] == "Kauf" and app._depot_note(state, "etf_days") == ""  # still measured once it buys
    _walk(depot, _flat(200, 90.0) + [(120, 120), (121, 121)], start="2026-01-26", runs={201})
    assert depot["positions"] and app._depot_note(state, "etf_days") == ""


def test_start_page_names_the_best_depot_of_the_common_period():
    import app

    state = _app_state()
    last, start = state["equity"][-1], state["equity"][1]
    assert app.best_depot_since(last, start) == ("Punkte-Score ab 60", pytest.approx(4.5))


@pytest.mark.parametrize("kind", ["old", "new"])
def test_trades_page_opens_with_old_and_new_state_and_every_depot(kind, tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    state = _app_state()
    if kind == "old":  # the file as it is before the first run with the new code
        for key in ("compare", "basket"):
            del state[key]
        state["portfolios"] = {k: v for k, v in state["portfolios"].items() if v["rule"] not in ("buffer", "etf")}
        state["equity"] = [{k: v for k, v in row.items() if k in ("day", "etf", *state["portfolios"])} for row in state["equity"]]
        state["config"] = {k: v for k, v in state["config"].items() if k not in ("spread_low", "spread_high", "costs_since", "hold_rank")}
    else:
        _walk(state["portfolios"]["etf_brake"], [(100, 100), (100, 101)])
        state["portfolios"]["points_buffer"]["positions"] = [
            {"symbol": "SAP.DE", "entry_price": 100.0, "last_price": 101.0, "stop": 85.0, "high_close": 101.0, "entry_day": "2026-11-05",
             "cost_eur": 5000.0, "score_at_buy": 50, "exit_day": "2026-11-09", "shares": 49}]
    path = tmp_path / "state.json"
    bot.save_state(state, path)
    monkeypatch.setattr(bot, "load_state", lambda *a, **k: json.loads(path.read_text(encoding="utf-8")))
    at = AppTest.from_string("import app\napp.render_bot_tab()\n", default_timeout=60)
    at.run()
    assert not at.exception
    options = at.radio(key="bot_depot_choice").options
    assert len(options) == (5 if kind == "old" else 12)
    for option in options:
        at.radio(key="bot_depot_choice").set_value(option).run()
        assert not at.exception, option
