"""Paper-trading bot: trades the Brodel 2.0 signals with a trailing stop-loss, forward only.

Rules (agreed in chat, 05.11.2026):
- Once a day after the last region run (america-3). The decision uses that day's snapshot only.
- No new orders when fewer than 90 % of the day's entries are fresh.
- Buy every fresh entry with Brodel 2.0 >= 60, highest score first, 5,000 EUR each, at most 20 positions.
  Orders are filled at the next trading day's open of the stock's exchange (1 EUR fee).
- Stop-loss 15 % below entry. It follows the highest close upwards and never goes down.
  Once the highest close is 25 % above entry the distance tightens to 10 %.
- A stop is triggered when the day's low touches it. If the stock opens below the stop
  (gap), it is sold at the open, otherwise at the stop price minus 0.5 % slippage
  (a triggered stop becomes a market order), but never below the day's low.
- A stock that was stopped out may be bought again only after 28 calendar days (about 20 trading days).

A second bot depot uses Brodel 3.0 and the same stop rules, but buys the best 2 % of the day
(at most 5 orders a day, at most 25 % per sector, nothing in the week before results).

Two more Rang-Score depots (since 11.11.2026, same rules as the Rang-Score depot):
- "Kaufpause": no new orders while the MSCI World ETF closes below its 200-day average.
- "Score-Ausstieg": a position whose Rang-Score is below 40 on 5 decision days in a row is
  sold at the next open, whatever the price did.

"Punkte-Score monatlich neu" (since 25.11.2026, replaces "the same buys without stop-loss", which
filled its 20 places in its first days and then never traded again): at every change of month it
holds the 20 stocks with the highest Punkte-Score. Stocks that dropped out are sold at the next
open, the new ones are bought from the following run on with the freed cash, split evenly over the
free places (so the depot stays fully invested like the ETF). No stop-loss.

Since 28.12.2026, all depots:
- A stock whose price sticks to a takeover offer (``price_pinned`` in the snapshot) is not bought;
  a held one is sold at the next open. The gain is capped, and after the delisting it could not be sold.
- Stock splits change shares, stop and prices of a held position, so a split is not taken for a crash.

Benchmark: a MSCI World ETF.
State lives in ``bot_depot/state.json`` (committed by the workflow).

    python paper_bot.py run       # daily step (workflow)
    python paper_bot.py status    # print positions and values
    python paper_bot.py reset     # start over with fresh capital
"""
from __future__ import annotations

import argparse
import json
import math
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import pandas as pd

import snapshot_store
from stock_agent import _resolve_utc_now, ensure_brodel_v2, load_signal_snapshot_history, primary_score, snapshot_day

STATE_FILE = Path("bot_depot/state.json")
WATCHLIST_NAME = "meine_watchlist.txt"
ETF_SYMBOL = "EUNL.DE"  # iShares Core MSCI World, Xetra, EUR

DEFAULT_CONFIG: dict[str, Any] = {
    "capital": 100_000.0,
    "position_budget": 5_000.0,
    "max_positions": 20,
    "buy_threshold": 60,
    "initial_stop": 0.15,
    "tight_stop": 0.10,
    "tighten_after_gain": 0.25,
    "cooldown_days": 28,
    "fee": 1.0,
    "stop_slippage": 0.005,
    "uk_stamp_duty": 0.005,
    "japan_lot": 100,
    "min_coverage": 0.90,
    "top_share": 0.02,
    "max_buys_per_day": 5,
    "sector_cap": 0.25,
    "earnings_block_days": 7,
    "order_expiry_days": 7,
    "regime_ma_days": 200,
    "exit_score": 40,
    "exit_days": 5,
}

PORTFOLIOS = {
    "bot": {"label": "Punkte-Score ab 60", "use_stop": True, "rule": "threshold"},
    "points_monthly": {"label": "Punkte-Score monatlich neu", "use_stop": False, "rule": "monthly"},
    "rank": {"label": "Rang-Score beste 2 %", "use_stop": True, "rule": "rank"},
    "rank_regime": {"label": "Rang-Score mit Kaufpause", "use_stop": True, "rule": "rank", "regime_filter": True},
    "rank_exit": {"label": "Rang-Score mit Score-Ausstieg", "use_stop": True, "rule": "rank", "score_exit": True},
}
PORTFOLIO_FLAGS = ("use_stop", "rule", "regime_filter", "score_exit")
RETIRED_PORTFOLIOS = ("no_stop",)  # removed 25.11.2026 together with its values in the equity curve

# exchange suffix -> (currency, price divisor); London quotes in pence
SUFFIX_CURRENCY = {
    "": ("USD", 1), "TO": ("CAD", 1), "V": ("CAD", 1), "NE": ("CAD", 1),
    "T": ("JPY", 1), "NS": ("INR", 1), "BO": ("INR", 1), "HK": ("HKD", 1), "AX": ("AUD", 1),
    "KS": ("KRW", 1), "KQ": ("KRW", 1), "SI": ("SGD", 1), "TW": ("TWD", 1),
    "L": ("GBP", 100), "IL": ("USD", 1), "SW": ("CHF", 1), "VX": ("CHF", 1),
    "ST": ("SEK", 1), "CO": ("DKK", 1), "OL": ("NOK", 1), "WA": ("PLN", 1),
}


# ----------------------------------------------------------------------------- helpers
def currency_of(symbol: str) -> tuple[str, int]:
    value = str(symbol).upper()
    if value.startswith("^"):
        return "USD", 1
    suffix = value.rsplit(".", 1)[1] if "." in value else ""
    return SUFFIX_CURRENCY.get(suffix, ("EUR", 1) if suffix else ("USD", 1))


def fx_symbol(currency: str) -> str | None:
    return None if currency == "EUR" else f"EUR{currency}=X"


def decision_cutoff(now: datetime) -> date:
    """Last day whose daily bars are complete everywhere (US closes 21:00 UTC)."""
    day = date.fromisoformat(snapshot_day(now))
    if 7 <= now.hour < 21 and now.date() == day:
        return day - timedelta(days=1)
    return day


def _bars_after(frame: pd.DataFrame | None, after: date, until: date) -> list[tuple[date, pd.Series]]:
    if frame is None or frame.empty:
        return []
    rows = []
    for stamp, bar in frame.iterrows():
        day = pd.Timestamp(stamp).date()
        if after < day <= until and all(pd.notna(bar.get(col)) for col in ("Open", "Low", "Close")):
            rows.append((day, bar))
    return rows


def _fx_rate(fx: dict[str, pd.DataFrame], currency: str, day: date) -> float | None:
    """EUR -> currency rate on ``day`` (last known close up to that day)."""
    symbol = fx_symbol(currency)
    if symbol is None:
        return 1.0
    frame = fx.get(symbol)
    if frame is None or frame.empty:
        return None
    closes = frame["Close"].dropna()
    closes = closes[[pd.Timestamp(i).date() <= day for i in closes.index]]
    return float(closes.iloc[-1]) if len(closes) else None


def to_eur(price: float, symbol: str, day: date, fx: dict[str, pd.DataFrame]) -> float | None:
    currency, divisor = currency_of(symbol)
    rate = _fx_rate(fx, currency, day)
    if rate is None or not rate or price is None or not math.isfinite(price):
        return None
    return price / divisor / rate


# ----------------------------------------------------------------------------- state
def new_state(now: datetime, config: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = {**DEFAULT_CONFIG, **(config or {})}
    state: dict[str, Any] = {
        "config": cfg,
        "started": snapshot_day(now),  # orders of this day and the ETF both start at the next open
        "last_run": None,
        "portfolios": {},
        "etf": {"symbol": ETF_SYMBOL, "cash": cfg["capital"], "shares": 0.0, "bought_on": None, "last_value": cfg["capital"]},
        "equity": [],
    }
    for key in PORTFOLIOS:
        state["portfolios"][key] = _new_portfolio(key, cfg, state["started"])
    return state


def _new_portfolio(key: str, cfg: dict[str, Any], started: str) -> dict[str, Any]:
    meta = PORTFOLIOS[key]
    portfolio = {"label": meta["label"], "started": started, "cash": cfg["capital"],
                 "positions": [], "pending": [], "trades": [], "cooldown": {}}
    portfolio.update({flag: meta[flag] for flag in PORTFOLIO_FLAGS if flag in meta})
    return portfolio


def ensure_portfolios(state: dict[str, Any], now: datetime) -> list[str]:
    """Add depots that did not exist when the state was created; they start with fresh capital today."""
    state["config"] = {**DEFAULT_CONFIG, **state.get("config", {})}
    for key in RETIRED_PORTFOLIOS:
        if state["portfolios"].pop(key, None) is not None:
            for point in state.get("equity", []):
                point.pop(key, None)
    added = [key for key in PORTFOLIOS if key not in state["portfolios"]]
    for key in added:
        state["portfolios"][key] = _new_portfolio(key, state["config"], snapshot_day(now))
    return added


def load_state(path: Path = STATE_FILE) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(state: dict[str, Any], path: Path = STATE_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    temp.replace(path)


# ----------------------------------------------------------------------------- trading logic
def stop_distance(position: dict[str, Any], cfg: dict[str, Any]) -> float:
    gain = position["high_close"] / position["entry_price"] - 1
    return cfg["tight_stop"] if gain > cfg["tighten_after_gain"] else cfg["initial_stop"]


def _sell(pf: dict, position: dict, day: date, price: float, reason: str, fx: dict, cfg: dict) -> bool:
    price_eur = to_eur(price, position["symbol"], day, fx)
    if price_eur is None:
        return False  # no FX rate yet: keep the position, retry next run
    proceeds = position["shares"] * price_eur - cfg["fee"]
    pf["cash"] += proceeds
    cost = position["cost_eur"]
    pf["trades"].append({
        "symbol": position["symbol"], "name": position.get("name", ""), "side": "Verkauf", "reason": reason,
        "day": day.isoformat(), "price": round(price, 4), "shares": position["shares"],
        "value_eur": round(proceeds, 2), "pnl_eur": round(proceeds - cost, 2),
        "pnl_pct": round((proceeds / cost - 1) * 100, 2) if cost else None,
        "held_since": position["entry_day"],
    })
    pf["cooldown"][position["symbol"]] = day.isoformat()
    return True


def market_above_average(frame: pd.DataFrame | None, day: date, ma_days: int) -> dict[str, Any] | None:
    """Last ETF close up to ``day`` against its ``ma_days``-day average; None while the history is too short."""
    if frame is None or frame.empty:
        return None
    closes = frame["Close"].dropna()
    closes = closes[[pd.Timestamp(i).date() <= day for i in closes.index]]
    if len(closes) < ma_days:
        return None
    close, average = float(closes.iloc[-1]), float(closes.iloc[-ma_days:].mean())
    return {"day": pd.Timestamp(closes.index[-1]).date().isoformat(), "close": round(close, 2),
            "average": round(average, 2), "above": close >= average}


def update_weak_days(pf: dict, snapshot: dict | None, cfg: dict, decision_day: date) -> list[str]:
    """Count decision days in a row with a Rang-Score below ``exit_score``; mark positions to sell at the next open."""
    items = snapshot_store.fresh_items(snapshot.get("items", [])) if snapshot else []
    scores = {item["symbol"]: item["brodel_score_v3"] for item in items if item.get("symbol") and item.get("brodel_score_v3") is not None}
    marked = []
    for position in pf["positions"]:
        score = scores.get(position["symbol"])
        if score is None:
            continue  # no fresh score today: the count stays
        position["weak_days"] = position.get("weak_days", 0) + 1 if score < cfg["exit_score"] else 0
        position["last_score"] = score
        if position["weak_days"] >= cfg["exit_days"] and not position.get("exit_day"):
            position["exit_day"] = decision_day.isoformat()
            marked.append(position["symbol"])
    return marked


def pinned_symbols(snapshot: dict | None) -> set[str]:
    """Stocks whose price sticks to a (probable) takeover offer."""
    items = snapshot_store.fresh_items(snapshot.get("items", [])) if snapshot else []
    return {item["symbol"] for item in items if item.get("symbol") and item.get("price_pinned")}


def mark_takeovers(pf: dict, pinned: set[str], decision_day: date) -> list[str]:
    """Mark held takeover targets to sell at the next open."""
    marked = []
    for position in pf["positions"]:
        if position["symbol"] in pinned and not position.get("exit_day"):
            position["exit_day"] = decision_day.isoformat()
            position["exit_reason"] = "Kurs klebt an einem Übernahmeangebot (Verkauf zur Eröffnung)"
            marked.append(position["symbol"])
    return marked


def _splits(frame: pd.DataFrame | None) -> list[tuple[date, float]]:
    if frame is None or "Stock Splits" not in frame:
        return []
    column = frame["Stock Splits"].fillna(0)
    return [(pd.Timestamp(day).date(), float(ratio)) for day, ratio in column.items() if ratio > 0 and ratio != 1]


def apply_splits(position: dict, frame: pd.DataFrame | None) -> float:
    """Convert a held position to the share count after new splits; returns the applied ratio.

    Yahoo restates all earlier prices at once, so this happens before any new bar is read, also for a
    split after the cutoff. Yahoo sometimes lists a split without restating them (too early, or a
    spin-off booked as split): the stored close of ``last_day`` against the same close today shows it.
    Then the price jump on the split day decides, and without a price after the split the next run.
    """
    through = date.fromisoformat(position.setdefault("splits_through", position["last_day"]))
    new = [(day, ratio) for day, ratio in _splits(frame) if day > through]
    if not new:
        return 1.0
    ratio = math.prod(value for _, value in new)
    last_day = date.fromisoformat(position["last_day"])
    same_day = [float(row["Close"]) for day, row in frame.iterrows()
                if pd.Timestamp(day).date() == last_day and pd.notna(row["Close"])]
    if same_day and same_day[0] > 0:
        restated = math.log(position["last_price"] / same_day[0])
        if abs(restated) < abs(restated - math.log(ratio)):
            after = [bar for _, bar in _bars_after(frame, max(new[0][0] - timedelta(days=1), last_day), date.max)]
            if not after:
                return 1.0
            jump = math.log(same_day[0] / float(after[0]["Open"]))
            if abs(jump) < abs(jump - math.log(ratio)):
                position["splits_through"] = new[-1][0].isoformat()  # the price never moved: no real split
                return 1.0
    shares = position["shares"] * ratio
    position["shares"] = round(shares) if abs(shares - round(shares)) < 1e-6 else round(shares, 6)
    for key in ("entry_price", "high_close", "stop", "last_price"):
        position[key] = round(position[key] / ratio, 6)
    position["splits_through"] = max(day for day, _ in new).isoformat()
    return ratio


def process_position(pf: dict, position: dict, bars: list[tuple[date, pd.Series]], fx: dict, cfg: dict) -> bool:
    """Walk new daily bars; returns False when the position was closed."""
    for day, bar in bars:
        if position.get("exit_day") and day > date.fromisoformat(position["exit_day"]):
            reason = position.get("exit_reason") or f"Rang-Score {cfg['exit_days']} Tage unter {cfg['exit_score']} (Verkauf zur Eröffnung)"
            if _sell(pf, position, day, float(bar["Open"]), reason, fx, cfg):
                return False
        if pf["use_stop"]:
            stop = position["stop"]
            if float(bar["Open"]) <= stop:
                if _sell(pf, position, day, float(bar["Open"]), "Stop-Loss (Kurslücke, Verkauf zur Eröffnung)", fx, cfg):
                    return False
            elif float(bar["Low"]) <= stop:
                # a triggered stop becomes a market order: assume a small slippage, never below the day's low
                price = max(float(bar["Low"]), stop * (1 - cfg.get("stop_slippage", 0.0)))
                if _sell(pf, position, day, price, "Stop-Loss", fx, cfg):
                    return False
        close = float(bar["Close"])
        position["high_close"] = max(position["high_close"], close)
        position["last_price"] = close
        position["last_day"] = day.isoformat()
        if pf["use_stop"]:
            position["stop"] = round(max(position["stop"], position["high_close"] * (1 - stop_distance(position, cfg))), 6)
    return True


def fill_pending(pf: dict, order: dict, bars: list[tuple[date, pd.Series]], fx: dict, cfg: dict) -> dict | None:
    """Fill a buy order at the first open after its decision day. Returns the new position or None."""
    if not bars:
        return None
    day, bar = bars[0]
    open_price = float(bar["Open"])
    open_eur = to_eur(open_price, order["symbol"], day, fx)
    if open_eur is None or open_eur <= 0:
        return None
    symbol = str(order["symbol"]).upper()
    unit_cost = open_eur * (1 + cfg.get("uk_stamp_duty", 0.0) if symbol.endswith(".L") else 1)
    lot = cfg.get("japan_lot", 1) if symbol.endswith(".T") else 1  # Tokyo trades in lots of 100
    budget = order.get("reserved", cfg["position_budget"])  # the monthly depot splits its cash, the others use 5,000 €
    shares = math.floor((budget - cfg["fee"]) / unit_cost / lot) * lot
    order["status"] = "done"
    if shares <= 0:
        pf["cash"] += order["reserved"]
        pf["cooldown"][order["symbol"]] = day.isoformat()  # do not try the same stock again tomorrow
        pf["trades"].append({"symbol": order["symbol"], "name": order.get("name", ""), "side": "Storniert",
                             "reason": "Kleinste Kaufmenge kostet mehr als das Budget", "day": day.isoformat()})
        return None
    cost = shares * unit_cost + cfg["fee"]
    pf["cash"] += order["reserved"] - cost
    position = {
        "symbol": order["symbol"], "name": order.get("name", ""), "score_at_buy": order["score"],
        "sector": order.get("sector", "Unbekannt"),
        "entry_day": day.isoformat(), "entry_price": open_price, "shares": shares, "cost_eur": round(cost, 2),
        "high_close": open_price, "stop": round(open_price * (1 - cfg["initial_stop"]), 6),
        "last_price": open_price, "last_day": day.isoformat(), "currency": currency_of(order["symbol"])[0],
    }
    pf["trades"].append({"symbol": order["symbol"], "name": order.get("name", ""), "side": "Kauf",
                         "reason": f"Score {order['score']}", "day": day.isoformat(),
                         "price": round(open_price, 4), "shares": shares, "value_eur": round(cost, 2)})
    return position


def buy_candidates(snapshot: dict | None, threshold: float) -> list[dict]:
    """Fresh entries of the decision snapshot at or above the threshold, best first."""
    items = snapshot_store.fresh_items(snapshot.get("items", [])) if snapshot else []
    scored = [(primary_score(ensure_brodel_v2(dict(item))), item) for item in items if item.get("symbol")]
    chosen = [(score, item) for score, item in scored if score >= threshold]
    chosen.sort(key=lambda pair: (-pair[0], str(pair[1]["symbol"])))
    pinned = pinned_symbols(snapshot)
    return [_candidate(item, score) for score, item in chosen if item["symbol"] not in pinned]


_PRICE_IN_SUMMARY = re.compile(r"^Kurs (\d+(?:\.\d+)?),")


def item_price(item: dict) -> float | None:
    """Last close of a snapshot entry. Snapshots before 25.11.2026 only have it in the Preis/Volumen text."""
    value = item.get("last_close")
    if isinstance(value, (int, float)) and value > 0:
        return float(value)
    summary = str(((item.get("signal_breakdown") or {}).get("Preis/Volumen") or {}).get("summary", ""))
    match = _PRICE_IN_SUMMARY.match(summary)
    return float(match.group(1)) if match else None


def _candidate(item: dict, score: float) -> dict:
    return {"symbol": item["symbol"], "name": item.get("name", ""), "score": score,
            "sector": str(item.get("sector") or "Unbekannt"), "price": item_price(item)}


def lot_too_expensive(cand: dict, day: date, fx: dict, cfg: dict) -> bool:
    """True when the smallest Tokyo lot costs more than the budget. Unknown price or rate: try the order."""
    if not str(cand["symbol"]).upper().endswith(".T") or not cand.get("price"):
        return False
    lot_eur = to_eur(cand["price"] * cfg.get("japan_lot", 1), cand["symbol"], day, fx)
    return lot_eur is not None and lot_eur > cfg["position_budget"] - cfg["fee"]


def _results_soon(item: dict, decision_day: date, days: int) -> bool:
    try:
        return 0 <= (date.fromisoformat(str(item.get("next_earnings"))[:10]) - decision_day).days <= days
    except ValueError:
        return False


def rank_candidates(snapshot: dict | None, cfg: dict, decision_day: date) -> list[dict]:
    """Best ``top_share`` of the day by Brodel 3.0, without stocks reporting results within a week."""
    items = snapshot_store.fresh_items(snapshot.get("items", [])) if snapshot else []
    scored = [item for item in items if item.get("symbol") and item.get("brodel_score_v3") is not None]
    scored.sort(key=lambda item: (-item["brodel_score_v3"], str(item["symbol"])))
    top = scored[: math.ceil(len(scored) * cfg["top_share"])]
    return [_candidate(item, item["brodel_score_v3"]) for item in top
            if not _results_soon(item, decision_day, cfg["earnings_block_days"]) and not item.get("price_pinned")]


def monthly_targets(snapshot: dict | None, cfg: dict) -> list[dict]:
    """The stocks with the highest Punkte-Score of the day, best first, no indices.

    Twice as many as the depot has places: the first ones are the target, the rest step in
    when a target cannot be bought (lot too expensive, no price after the decision)."""
    items = snapshot_store.fresh_items(snapshot.get("items", [])) if snapshot else []
    scored = [(primary_score(ensure_brodel_v2(dict(item))), item) for item in items
              if item.get("symbol") and not str(item["symbol"]).startswith("^") and not item.get("price_pinned")]
    scored.sort(key=lambda pair: (-pair[0], str(pair[1]["symbol"])))
    return [_candidate(item, score) for score, item in scored[: 2 * cfg["max_positions"]]]


def rebalance_monthly(pf: dict, snapshot: dict | None, cfg: dict, decision_day: date, fx: dict, skipped: list) -> tuple[list[dict], list[str]]:
    """At a new month: new target list, holdings that left it are sold at the next open. Every day: buy missing targets."""
    month = decision_day.strftime("%Y-%m")
    sells: list[str] = []
    if pf.get("rebalance_month") != month:
        targets = monthly_targets(snapshot, cfg)
        if not targets:
            return [], []
        pf["targets"] = targets
        pf["rebalance_month"] = month
        wanted = {cand["symbol"] for cand in targets[: cfg["max_positions"]]}
        for position in pf["positions"]:
            if position["symbol"] not in wanted and not position.get("exit_day"):
                position["exit_day"] = decision_day.isoformat()
                position["exit_reason"] = "Nicht mehr unter den 20 besten im Punkte-Score (Verkauf zur Eröffnung)"
                sells.append(position["symbol"])
        pf["pending"], dropped = ([o for o in pf["pending"] if o["symbol"] in wanted],
                                  [o for o in pf["pending"] if o["symbol"] not in wanted])
        for order in dropped:  # an order of last month that is no target any more
            pf["cash"] += order["reserved"]
    # Held stocks marked for sale still use their place: the freed cash buys from the next run on.
    # The free cash is split evenly over the free places, so the depot stays fully invested.
    free = cfg["max_positions"] - len(pf["positions"]) - len(pf["pending"])
    if free <= 0 or pf["cash"] < cfg["fee"] * 10:
        return [], sells
    budget = round(pf["cash"] / free, 2)
    pinned = pinned_symbols(snapshot)  # an offer may have come after the list was made
    placed = place_orders(pf, [cand for cand in pf.get("targets", []) if cand["symbol"] not in pinned], decision_day,
                          {**cfg, "cooldown_days": 0, "position_budget": budget}, fx=fx, skipped=skipped)
    return placed, sells


def data_coverage(snapshot: dict | None) -> tuple[float, float]:
    """Share of today's entries with fresh data, and share of those with a Brodel 3.0 score."""
    items = (snapshot or {}).get("items", []) or []
    fresh = snapshot_store.fresh_items(items)
    scored = [item for item in fresh if item.get("brodel_score_v3") is not None]
    return (len(fresh) / len(items) if items else 0.0, len(scored) / len(fresh) if fresh else 0.0)


def place_orders(
    pf: dict,
    candidates: list[dict],
    decision_day: date,
    cfg: dict,
    max_new: int | None = None,
    sector_limit: int | None = None,
    fx: dict | None = None,
    skipped: list | None = None,
) -> list[dict]:
    held = {p["symbol"] for p in pf["positions"]} | {o["symbol"] for o in pf["pending"]}
    sectors: dict[str, int] = {}
    for entry in pf["positions"] + pf["pending"]:
        sectors[entry.get("sector", "Unbekannt")] = sectors.get(entry.get("sector", "Unbekannt"), 0) + 1
    placed = []
    for cand in candidates:
        if len(pf["positions"]) + len(pf["pending"]) >= cfg["max_positions"]:
            break
        if max_new is not None and len(placed) >= max_new:
            break
        if sector_limit is not None and sectors.get(cand.get("sector", "Unbekannt"), 0) >= sector_limit:
            continue
        if cand["symbol"] in held:
            continue
        if fx is not None and lot_too_expensive(cand, decision_day, fx, cfg):
            if skipped is not None:
                skipped.append(cand["symbol"])  # the next candidate gets the slot instead
            continue
        sold_on = pf["cooldown"].get(cand["symbol"])
        if sold_on and (decision_day - date.fromisoformat(sold_on)).days < cfg["cooldown_days"]:
            continue
        if pf["cash"] < cfg["position_budget"]:
            break
        pf["cash"] -= cfg["position_budget"]
        order = {**cand, "order_day": decision_day.isoformat(), "reserved": cfg["position_budget"], "status": "open"}
        pf["pending"].append(order)
        held.add(cand["symbol"])
        sectors[cand.get("sector", "Unbekannt")] = sectors.get(cand.get("sector", "Unbekannt"), 0) + 1
        placed.append(order)
    return placed


def portfolio_value(pf: dict, fx: dict, day: date) -> float:
    total = pf["cash"] + sum(order["reserved"] for order in pf["pending"])
    for position in pf["positions"]:
        value = to_eur(position["last_price"], position["symbol"], day, fx)
        if value is not None:
            position["last_value_eur"] = round(value * position["shares"], 2)
        total += position.get("last_value_eur", position["cost_eur"])
    return round(total, 2)


def step(state: dict, snapshot: dict | None, bars: dict[str, pd.DataFrame], fx: dict[str, pd.DataFrame], now: datetime) -> dict:
    """One daily run for all portfolios. Idempotent: bars are processed once, orders once per day."""
    cfg = state["config"]
    cutoff = decision_cutoff(now)
    decision_day = date.fromisoformat(snapshot_day(now))
    summary: dict[str, Any] = {"cutoff": cutoff.isoformat(), "decision_day": decision_day.isoformat()}
    fresh_share, scored_share = data_coverage(snapshot)
    data_ok = fresh_share >= cfg.get("min_coverage", 0.0)
    state["coverage"] = {"day": decision_day.isoformat(), "fresh": round(fresh_share, 3), "scored": round(scored_share, 3)}
    summary["coverage"] = state["coverage"]
    regime = market_above_average(bars.get(state["etf"]["symbol"]), cutoff, cfg["regime_ma_days"])
    state["regime"] = regime
    summary["regime"] = regime

    for key, pf in state["portfolios"].items():
        # 1. fill orders of earlier days at the next open
        still_open = []
        for order in pf["pending"]:
            order_bars = _bars_after(bars.get(order["symbol"]), date.fromisoformat(order["order_day"]), cutoff)
            position = fill_pending(pf, order, order_bars, fx, cfg)
            if position is not None:
                # the prices of this download already contain every split it lists
                position["splits_through"] = max([position["entry_day"]] + [d.isoformat() for d, _ in _splits(bars.get(order["symbol"]))])
                # the stop is active from the fill day on: the low of the fill day already counts
                if process_position(pf, position, order_bars, fx, cfg):
                    pf["positions"].append(position)
            elif order.get("status") != "done":
                age = (cutoff - date.fromisoformat(order["order_day"])).days
                if age > cfg["order_expiry_days"]:
                    pf["cash"] += order["reserved"]
                    pf["trades"].append({"symbol": order["symbol"], "name": order.get("name", ""), "side": "Storniert",
                                         "reason": "Keine Kursdaten nach der Kaufentscheidung", "day": cutoff.isoformat()})
                else:
                    still_open.append(order)
        pf["pending"] = still_open

        # 2. walk new bars of held positions (stops, trailing)
        kept = []
        for position in pf["positions"]:
            ratio = apply_splits(position, bars.get(position["symbol"]))
            if ratio != 1:
                summary.setdefault("splits", {})[position["symbol"]] = ratio
            new_bars = _bars_after(bars.get(position["symbol"]), date.fromisoformat(position["last_day"]), cutoff)
            if process_position(pf, position, new_bars, fx, cfg):
                kept.append(position)
        pf["positions"] = kept

        # 3. new orders from today's snapshot (once per decision day)
        if pf.get("last_decision") != decision_day.isoformat():
            placed, too_expensive = [], []
            takeovers = mark_takeovers(pf, pinned_symbols(snapshot), decision_day)
            if takeovers:
                summary[f"{key}_takeovers"] = takeovers
            if pf.get("score_exit"):
                summary[f"{key}_exits"] = update_weak_days(pf, snapshot, cfg, decision_day)
            if pf.get("rule") == "monthly":
                if data_ok:
                    placed, sells = rebalance_monthly(pf, snapshot, cfg, decision_day, fx, too_expensive)
                    if sells:
                        summary[f"{key}_sells"] = sells
            elif pf.get("regime_filter") and regime is not None and not regime["above"]:
                summary[f"{key}_paused"] = True  # ETF below its average: no new orders today
                pf["paused_days"] = pf.get("paused_days", 0) + 1  # shown on the Trades page
            elif pf.get("rule") == "rank":
                if data_ok and scored_share >= cfg.get("min_coverage", 0.0):
                    placed = place_orders(
                        pf, rank_candidates(snapshot, cfg, decision_day), decision_day, cfg,
                        max_new=cfg["max_buys_per_day"],
                        sector_limit=math.floor(cfg["sector_cap"] * cfg["max_positions"]),
                        fx=fx, skipped=too_expensive,
                    )
            elif data_ok:
                placed = place_orders(pf, buy_candidates(snapshot, cfg["buy_threshold"]), decision_day, cfg,
                                      fx=fx, skipped=too_expensive)
            pf["last_decision"] = decision_day.isoformat()
            summary[f"{key}_orders"] = [o["symbol"] for o in placed]
            if too_expensive:
                summary[f"{key}_lot_too_expensive"] = too_expensive

    # ETF benchmark: invest everything at the first available open
    etf = state["etf"]
    # bought at the first open after the start day, like the bot's first orders
    etf_bars = _bars_after(bars.get(etf["symbol"]), date.fromisoformat(state["started"]), cutoff)
    if etf["bought_on"] is None and etf_bars:
        day, bar = etf_bars[0]
        etf["shares"] = (etf["cash"] - cfg["fee"]) / float(bar["Open"])
        etf["cash"] = 0.0
        etf["bought_on"] = day.isoformat()
    if etf["bought_on"] and etf_bars:
        split = math.prod(ratio for day, ratio in _splits(bars.get(etf["symbol"])) if day > date.fromisoformat(etf["bought_on"]))
        etf["last_value"] = round(etf["cash"] + etf["shares"] * split * float(etf_bars[-1][1]["Close"]), 2)

    point = {"day": cutoff.isoformat(), "etf": etf["last_value"]}
    for key, pf in state["portfolios"].items():
        point[key] = portfolio_value(pf, fx, cutoff)
    state["equity"] = [p for p in state["equity"] if p["day"] != point["day"]] + [point]
    state["last_run"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    summary["equity"] = point
    return summary


# ----------------------------------------------------------------------------- data
def symbols_needed(state: dict) -> list[str]:
    symbols = {state["etf"]["symbol"]}
    for pf in state["portfolios"].values():
        symbols.update(p["symbol"] for p in pf["positions"])
        symbols.update(o["symbol"] for o in pf["pending"])
    return sorted(symbols)


def download_bars(symbols: list[str], start: date) -> dict[str, pd.DataFrame]:
    """Daily OHLC for few symbols in one request."""
    import yfinance as yf

    if not symbols:
        return {}
    raw = yf.download(symbols, start=start.isoformat(), auto_adjust=False, actions=True, group_by="ticker", progress=False, threads=True)
    result: dict[str, pd.DataFrame] = {}
    for symbol in symbols:
        try:
            frame = raw[symbol] if isinstance(raw.columns, pd.MultiIndex) else raw
        except KeyError:
            continue
        columns = [c for c in ("Open", "High", "Low", "Close", "Stock Splits") if c in frame]
        frame = frame[columns].dropna(subset=["Close"])
        if not frame.empty:
            result[symbol] = frame
    return result


def run(
    now: datetime | None = None,
    state_path: Path = STATE_FILE,
    loader: Callable[[list[str], date], dict[str, pd.DataFrame]] = download_bars,
    snapshot: dict | None = None,
) -> dict:
    now = _resolve_utc_now(now)
    state = load_state(state_path) or new_state(now)
    ensure_portfolios(state, now)
    if snapshot is None:
        history = load_signal_snapshot_history(WATCHLIST_NAME)
        snapshot = history[-1] if history else None
        if snapshot and snapshot_store._day_of(snapshot) != snapshot_day(now):
            snapshot = None  # no snapshot for today: manage positions, but no new buys
    symbols = symbols_needed(state)  # new orders need prices only from the next run on
    currencies = {currency_of(s)[0] for s in symbols} | {"JPY"}  # JPY: lot costs of Tokyo candidates
    fx_symbols = sorted(filter(None, (fx_symbol(c) for c in currencies)))
    oldest = min(
        [date.fromisoformat(state["started"])]
        + [date.fromisoformat(p["last_day"]) for pf in state["portfolios"].values() for p in pf["positions"]]
        + [date.fromisoformat(o["order_day"]) for pf in state["portfolios"].values() for o in pf["pending"]]
        # the 200-day average of the ETF needs about 290 calendar days of closes
        + [decision_cutoff(now) - timedelta(days=int(state["config"]["regime_ma_days"] * 1.6))]
    ) - timedelta(days=10)
    data = loader(symbols + fx_symbols, oldest)
    fx = {s: data[s] for s in fx_symbols if s in data}
    summary = step(state, snapshot, data, fx, now)
    save_state(state, state_path)
    return summary


def status_text(state: dict) -> str:
    lines = [f"Start {state['started']}, letzter Lauf {state['last_run']}"]
    last = state["equity"][-1] if state["equity"] else {}
    for key, pf in state["portfolios"].items():
        lines.append(f"\n{pf['label']}: {last.get(key, pf['cash']):,.2f} EUR, Cash {pf['cash']:,.2f}, "
                     f"{len(pf['positions'])} Positionen, {len(pf['pending'])} offene Orders")
        for p in pf["positions"]:
            lines.append(f"  {p['symbol']:10s} seit {p['entry_day']}  Kauf {p['entry_price']:.2f}  "
                         f"aktuell {p['last_price']:.2f}  Stop {p['stop']:.2f}")
    lines.append(f"\nETF {state['etf']['symbol']}: {state['etf']['last_value']:,.2f} EUR")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="StockWatcher paper-trading bot")
    parser.add_argument("command", choices=("run", "status", "reset"))
    args = parser.parse_args(argv)
    if args.command == "run":
        print(json.dumps(run(), indent=1, ensure_ascii=False))
    elif args.command == "status":
        state = load_state()
        print(status_text(state) if state else "Noch kein Bot-Depot angelegt.")
    else:
        save_state(new_state(datetime.now(timezone.utc)))
        print("Bot-Depot neu angelegt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
