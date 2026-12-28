from __future__ import annotations

import csv
import hashlib
import json
import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from functools import lru_cache
from io import StringIO
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
from typing import Any

from bs4 import BeautifulSoup
import pandas as pd
import requests
import yfinance as yf
import snapshot_store

try:
    from google import genai
    _GEMINI_AVAILABLE = True
except Exception:
    _GEMINI_AVAILABLE = False


DEFAULT_ANALYST_LOOKBACK_DAYS = 120
DEFAULT_NEWS_ITEMS = 5
DEFAULT_MAPPING_FILE = "stock_mappings.txt"
DEFAULT_WATCHLIST_DIR = "watchlists"
DEFAULT_ALERT_LOOKAHEAD_DAYS = 30
DEFAULT_SIGNAL_NEWS_WINDOW_DAYS = 7
DEFAULT_SIGNAL_HISTORY_DIR = "signal_history"

# Pre-populated mappings for international / numeric index constituents (e.g. Nikkei 225)
NIKKEI_225_NAMES: dict[str, str] = {}
_nikkei_json_path = Path(__file__).parent / "nikkei_225_names.json"
if _nikkei_json_path.exists():
    try:
        NIKKEI_225_NAMES = json.loads(_nikkei_json_path.read_text(encoding="utf-8"))
    except Exception:
        pass

INDEX_CONSTITUENT_NAMES: dict[str, str] = dict(NIKKEI_225_NAMES)

INDEX_DEFINITIONS = {
    "DAX": {
        "aliases": {"DAX", "INDEX:DAX", "^GDAXI"},
        "url": "https://en.wikipedia.org/wiki/DAX",
        "table_index": 4,
        "ticker_column": "Ticker",
        "name_column": "Company",
    },
    "S&P 500": {
        "aliases": {"S&P500", "S&P 500", "SP500", "INDEX:S&P500", "INDEX:S&P 500", "^GSPC"},
        "url": "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
        "table_index": 0,
        "ticker_column": "Symbol",
        "name_column": "Security",
    },
    "Dow Jones": {
        "aliases": {"DOW", "DOW JONES", "DOW JONES INDUSTRIAL AVERAGE", "DJIA", "INDEX:DOW", "^DJI"},
        "url": "https://en.wikipedia.org/wiki/List_of_Dow_Jones_Industrial_Average_companies",
        "table_index": 0,
        "ticker_column": "Symbol",
        "name_column": "Company",
    },
    "Nasdaq-100": {
        "aliases": {"NASDAQ", "NASDAQ-100", "NASDAQ 100", "NASDAQ100", "NDX", "^NDX", "INDEX:NASDAQ100", "INDEX:NASDAQ-100"},
        "url": "https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies",
        "table_index": 0,
        "ticker_column": "Ticker",
        "name_column": "Company",
    },
    "MDAX": {
        "aliases": {"MDAX", "INDEX:MDAX", "^MDAXI"},
        "url": "https://en.wikipedia.org/wiki/MDAX",
        "table_index": 2,
        "ticker_column": "Symbol",
        "name_column": "Name",
        "suffix": ".DE",
    },
    "CAC 40": {
        "aliases": {"CAC 40", "CAC40", "CAC", "INDEX:CAC40", "INDEX:CAC 40", "^FCHI"},
        "url": "https://en.wikipedia.org/wiki/CAC_40",
        "table_index": 4,
        "ticker_column": "Ticker",
        "name_column": "Company",
    },
    "EURO STOXX 50": {
        "aliases": {"EURO STOXX 50", "EURO STOXX", "STOXX 50", "STOXX50E", "INDEX:STOXX50E", "^STOXX50E"},
        "url": "https://en.wikipedia.org/wiki/EURO_STOXX_50",
        "table_index": 3,
        "ticker_column": "Ticker",
    },
    "FTSE 100": {
        "aliases": {"FTSE 100", "FTSE", "FTSE100", "UK100", "INDEX:FTSE", "^FTSE"},
        "url": "https://en.wikipedia.org/wiki/FTSE_100_Index",
        "table_index": 6,
        "ticker_column": "Ticker",
        "name_column": "Company",
        "suffix": ".L",
    },
    "SMI": {
        "aliases": {"SMI", "SWISS MARKET INDEX", "INDEX:SMI", "^SSMI"},
        "url": "https://en.wikipedia.org/wiki/Swiss_Market_Index",
        "table_index": 2,
        "ticker_column": "Ticker",
        "name_column": "Company",
        "suffix": ".SW",
    },
    "Nifty 50": {
        "aliases": {"NIFTY", "NIFTY 50", "NIFTY50", "INDEX:NIFTY50", "^NSEI"},
        "url": "https://en.wikipedia.org/wiki/NIFTY_50",
        "table_index": 1,
        "ticker_column": "Symbol",
        "name_column": "Company name",
        "suffix": ".NS",
    },
    "S&P/TSX 60": {
        "aliases": {"TSX 60", "TSX", "S&P/TSX 60", "INDEX:TSX60", "^GSPTSE"},
        "url": "https://en.wikipedia.org/wiki/S%26P/TSX_60",
        "table_index": 1,
        "ticker_column": "Symbol",
        "name_column": "Company",
        "suffix": ".TO",
    },
    "TecDAX": {
        "aliases": {"TECDAX", "INDEX:TECDAX", "^TECDAXI"},
        "url": "https://de.wikipedia.org/wiki/TecDAX",
        "table_index": 5,
        "ticker_column": "Symbol[9]",
        "name_column": "Name",
        "suffix": ".DE",
    },
    "Nikkei 225": {
        "aliases": {"NIKKEI", "NIKKEI 225", "NIKKEI225", "^N225", "INDEX:NIKKEI"},
        "url": "https://de.wikipedia.org/wiki/Nikkei_225",
        "table_index": 8,
        "ticker_column": "Code",
        "name_column": "Name",
        "suffix": ".T",
        "fallback_symbols": list(NIKKEI_225_NAMES.keys()),
        "fallback_names": dict(NIKKEI_225_NAMES),
    },
    "PHLX Semiconductor Sector": {
        "aliases": {
            "PHLX SEMICONDUCTOR SECTOR",
            "PHLX SEMICONDUCTOR",
            "PHLX",
            "SOX",
            "^SOX",
            "SOXX",
            "INDEX:SOX",
            "INDEX:PHLX",
            "PHILADELPHIA SEMICONDUCTOR",
            "PHILADELPHIA SEMICONDUCTOR INDEX",
        },
        "url": "https://en.wikipedia.org/wiki/PHLX_Semiconductor_Sector",
        "parser": "list",
        "fallback_symbols": [
            "NVDA", "AMD", "INTC", "ASML", "TSM", "AVGO", "QCOM", "AMAT", "LRCX", "TXN",
            "MU", "ADI", "MPWR", "KLAC", "NXPI", "MRVL", "MCHP", "ON", "QRVO", "SWKS",
            "TER", "ENTG", "GFS", "LSCC", "ACLS", "ALGM", "AMKR", "COHR", "RMBS", "WOLF"
        ],
        "fallback_names": {
            "NVDA": "NVIDIA Corporation",
            "AMD": "Advanced Micro Devices, Inc.",
            "INTC": "Intel Corporation",
            "ASML": "ASML Holding N.V.",
            "TSM": "Taiwan Semiconductor Manufacturing Company Limited",
            "AVGO": "Broadcom Inc.",
            "QCOM": "QUALCOMM Incorporated",
            "AMAT": "Applied Materials, Inc.",
            "LRCX": "Lam Research Corporation",
            "TXN": "Texas Instruments Incorporated",
            "MU": "Micron Technology, Inc.",
            "ADI": "Analog Devices, Inc.",
            "MPWR": "Monolithic Power Systems, Inc.",
            "KLAC": "KLA Corporation",
            "NXPI": "NXP Semiconductors N.V.",
            "MRVL": "Marvell Technology, Inc.",
            "MCHP": "Microchip Technology Incorporated",
            "ON": "ON Semiconductor Corporation",
            "QRVO": "Qorvo, Inc.",
            "SWKS": "Skyworks Solutions, Inc.",
            "TER": "Teradyne, Inc.",
            "ENTG": "Entegris, Inc.",
            "GFS": "GLOBALFOUNDRIES Inc.",
            "LSCC": "Lattice Semiconductor Corporation",
            "ACLS": "Axcelis Technologies, Inc.",
            "ALGM": "Allegro Microsystems, Inc.",
            "AMKR": "Amkor Technology, Inc.",
            "COHR": "Coherent Corp.",
            "RMBS": "Rambus, Inc.",
            "WOLF": "Wolfspeed, Inc.",
        },
    },
    "NASDAQ Biotechnology Index": {
        "aliases": {
            "NASDAQ BIOTECHNOLOGY INDEX",
            "NASDAQ BIOTECHNOLOGY",
            "NBI",
            "^NBI",
            "IBB",
            "IBBQ",
            "INDEX:NBI",
            "INDEX:NASDAQ BIOTECHNOLOGY",
        },
        "url": "https://indexes.nasdaqomx.com/Index/WeightingData",
        "parser": "nasdaq_api",
        "post_data": {"id": "NBI", "timeOfDay": "SOD"},
        "fallback_symbols": [
            "GILD", "AMGN", "VRTX", "REGN", "MRNA", "BIIB", "ILMN", "ARGX", "NTRA", "RVMD",
            "ALNY", "INCY", "BMRN", "BGNE", "LEGN", "CRSP", "EXAS", "HALO", "NBIX", "SRPT"
        ],
        "fallback_names": {
            "GILD": "Gilead Sciences Inc",
            "AMGN": "Amgen Inc",
            "VRTX": "Vertex Pharmaceuticals Inc",
            "REGN": "Regeneron Pharmaceuticals Inc",
            "MRNA": "Moderna Inc",
            "BIIB": "Biogen Inc",
            "ILMN": "Illumina Inc",
            "ARGX": "argenx SE",
            "NTRA": "Natera Inc",
            "RVMD": "Revolution Medicines Inc",
            "ALNY": "Alnylam Pharmaceuticals Inc",
            "INCY": "Incyte Corp",
            "BMRN": "BioMarin Pharmaceutical Inc",
            "BGNE": "BeiGene Ltd",
            "LEGN": "Legend Biotech Corp",
            "CRSP": "CRISPR Therapeutics AG",
            "EXAS": "Exact Sciences Corp",
            "HALO": "Halozyme Therapeutics Inc",
            "NBIX": "Neurocrine Biosciences Inc",
            "SRPT": "Sarepta Therapeutics Inc",
        },
    },
}


def parse_watchlist_text(file_text: str) -> list[str]:
    """Parse a plain text watchlist into a de-duplicated list of entries."""
    symbols: list[str] = []
    seen: set[str] = set()

    for raw_line in file_text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue

        for chunk in line.replace(";", ",").split(","):
            symbol = chunk.strip()
            if not symbol:
                continue

            expanded_entries = expand_watchlist_entry(symbol)
            for expanded_symbol in expanded_entries:
                dedupe_key = expanded_symbol.upper()
                if not expanded_symbol or dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                symbols.append(expanded_symbol)

    return symbols


def summarize_index_entries(file_text: str) -> dict[str, list[dict[str, Any]]]:
    supported: list[dict[str, Any]] = []
    unsupported: list[dict[str, Any]] = []

    seen_supported: set[str] = set()
    seen_unsupported: set[str] = set()

    for raw_line in file_text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue

        for chunk in line.replace(";", ",").split(","):
            entry = chunk.strip()
            if not entry:
                continue

            matched_index = _match_index_alias(entry)
            if matched_index:
                dedupe_key = matched_index.upper()
                if dedupe_key in seen_supported:
                    continue
                seen_supported.add(dedupe_key)
                supported.append(
                    {
                        "entry": entry,
                        "index_name": matched_index,
                        "count": len(load_index_constituents(matched_index)),
                    }
                )
                continue

            if _looks_like_index_candidate(entry):
                dedupe_key = entry.upper()
                if dedupe_key in seen_unsupported:
                    continue
                seen_unsupported.add(dedupe_key)
                unsupported.append(
                    {
                        "entry": entry,
                        "reason": "Indexaehnlicher Eintrag, aber aktuell ohne Komponenten-Mapping.",
                    }
                )

    return {"supported": supported, "unsupported": unsupported}


def expand_watchlist_entry(entry: str) -> list[str]:
    normalized = entry.strip()
    if not normalized:
        return []

    index_name = _match_index_alias(normalized)
    if not index_name:
        return [normalized]

    index_symbols = load_index_constituents(index_name)
    return index_symbols or [normalized]


def build_watchlist_summary(file_text: str, mapping_text: str | None = None) -> list[dict[str, Any]]:
    """Build a per-symbol market briefing from a watchlist text file."""
    entries = parse_watchlist_text(file_text)
    symbol_mappings = parse_symbol_mappings(mapping_text or "")
    return [build_symbol_summary(entry, symbol_mappings) for entry in entries]


def build_watchlist_alerts(
    file_text: str,
    mapping_text: str | None = None,
    lookahead_days: int = DEFAULT_ALERT_LOOKAHEAD_DAYS,
) -> list[dict[str, Any]]:
    summaries = build_watchlist_summary(file_text, mapping_text)
    alerts: list[dict[str, Any]] = []

    for item in summaries:
        alert_items: list[str] = []

        if item["analyst_actions"]["items"]:
            alert_items.append(f"Analysten: {item['analyst_actions']['items'][0]}")

        if item["insider_activity"]["items"]:
            alert_items.append(f"Insider: {item['insider_activity']['items'][0]}")

        for next_date in item["next_dates"]:
            date_value = _extract_first_date(next_date)
            if date_value is None:
                continue
            if 0 <= (date_value.date() - datetime.utcnow().date()).days <= lookahead_days:
                alert_items.append(f"Termin: {next_date}")

        if alert_items:
            alerts.append(
                {
                    "symbol": item["symbol"],
                    "name": item["name"],
                    "input_name": item["input_name"],
                    "resolution_note": item["resolution_note"],
                    "items": _dedupe_preserve_order(alert_items),
                }
            )

    return alerts


def build_watchlist_signal_monitor(file_text: str, mapping_text: str | None = None) -> list[dict[str, Any]]:
    entries = parse_watchlist_text(file_text)
    symbol_mappings = parse_symbol_mappings(mapping_text or "")
    results = [build_symbol_signal_monitor(entry, symbol_mappings) for entry in entries]
    enriched_results = add_watchlist_peer_context(results)
    return sorted(enriched_results, key=primary_score, reverse=True)


def ensure_signal_history_dir(directory: str = DEFAULT_SIGNAL_HISTORY_DIR) -> Path:
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    return path


MAX_SIGNAL_HISTORY_SNAPSHOTS = 3665


# Runs after midnight UTC (delayed US runs, GitHub starts hours late) still belong to the
# previous trading day. Saturday catch-up runs also count towards Friday's completed trading day.
SNAPSHOT_DAY_SHIFT_HOURS = 9


def _resolve_utc_now(now: datetime | None = None) -> datetime:
    """Return ``now`` or ``SNAPSHOT_NOW_UTC`` (pinned at workflow chain start), else current UTC."""
    if now is not None:
        return now
    raw = os.environ.get("SNAPSHOT_NOW_UTC", "").strip()
    if raw:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def snapshot_day(now: datetime | None = None) -> str:
    now = _resolve_utc_now(now)
    day = (now - timedelta(hours=SNAPSHOT_DAY_SHIFT_HOURS)).date()
    if day.weekday() == 5:
        day -= timedelta(days=1)
    return day.isoformat()


def snapshot_timestamp(now: datetime | None = None) -> str:
    now = _resolve_utc_now(now)
    day = snapshot_day(now)
    return now.strftime("%Y-%m-%dT%H:%M:%SZ") if now.date().isoformat() == day else f"{day}T23:59:59Z"


def merge_group_run(
    watchlist_name: str,
    new_items: list[dict[str, Any]],
    allowed_symbols: set[str] | None = None,
    now: datetime | None = None,
    directory: str = DEFAULT_SIGNAL_HISTORY_DIR,
) -> list[dict[str, Any]]:
    """Full item list for today's snapshot: this group's results plus the other groups' latest entries."""
    history = load_signal_snapshot_history(watchlist_name, directory)
    return snapshot_store.merge_into_day(history[-1] if history else None, snapshot_day(now), new_items, allowed_symbols)


def _snapshot_key(watchlist_name: str) -> str:
    return _sanitize_watchlist_name(watchlist_name).removesuffix(".txt")


def save_signal_snapshot(
    watchlist_name: str,
    signal_items: list[dict[str, Any]],
    directory: str = DEFAULT_SIGNAL_HISTORY_DIR,
    max_history: int = MAX_SIGNAL_HISTORY_SNAPSHOTS,
    now: datetime | None = None,
) -> Path:
    """Store today's snapshot as its own compressed daily file (replaces an earlier run of the same day).

    A legacy single-file history is split into daily files on the first save.
    """
    history_dir = ensure_signal_history_dir(directory)
    key = _snapshot_key(watchlist_name)
    snapshot_store.migrate_legacy_file(history_dir, key)
    snapshot = {"timestamp": snapshot_timestamp(now), "items": signal_items}
    snapshot, _ = snapshot_store.fill_missing_from_same_day(history_dir, key, snapshot)
    path = snapshot_store.write_daily_snapshot(history_dir, key, snapshot)
    snapshot_store.prune_daily_files(history_dir, key, max_history)
    return path


def load_signal_snapshot_history(
    watchlist_name: str,
    directory: str = DEFAULT_SIGNAL_HISTORY_DIR,
) -> list[dict[str, Any]]:
    history_dir = ensure_signal_history_dir(directory)
    return snapshot_store.load_history(history_dir, _snapshot_key(watchlist_name))


def build_signal_delta_report(
    current_items: list[dict[str, Any]],
    previous_snapshot: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    if not previous_snapshot:
        return []

    previous_items = previous_snapshot.get("items", []) if isinstance(previous_snapshot, dict) else []
    previous_by_symbol = {
        str(item.get("symbol")): item
        for item in previous_items
        if isinstance(item, dict) and item.get("symbol")
    }

    deltas: list[dict[str, Any]] = []
    for item in current_items:
        symbol = item.get("symbol")
        previous_item = previous_by_symbol.get(symbol)
        if not snapshot_store.is_fresh_measurement(item) or (
            previous_item is not None and not snapshot_store.is_fresh_measurement(previous_item)
        ):
            continue  # a failed or carried-over entry on either day is no score change
        previous_score = primary_score(ensure_brodel_v2(dict(previous_item))) if previous_item else 0
        current_score = primary_score(ensure_brodel_v2(dict(item)))
        score_delta = current_score - previous_score

        current_signals = set(item.get("signal_items", []))
        previous_signals = set(previous_item.get("signal_items", [])) if previous_item else set()
        new_signals = sorted(current_signals - previous_signals)

        if previous_item is None:
            change_type = "Neu"
        elif score_delta > 0:
            change_type = "Gestiegen"
        elif score_delta < 0:
            change_type = "Gefallen"
        elif new_signals:
            change_type = "Neue Signale"
        else:
            continue

        deltas.append(
            {
                "symbol": symbol,
                "name": item.get("name"),
                "current_score": current_score,
                "previous_score": previous_score,
                "score_delta": score_delta,
                "change_type": change_type,
                "new_signals": new_signals,
            }
        )

    return sorted(deltas, key=lambda entry: (entry["score_delta"], entry["current_score"]), reverse=True)


def ensure_watchlist_dir(directory: str = DEFAULT_WATCHLIST_DIR) -> Path:
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    return path


def list_watchlist_files(directory: str = DEFAULT_WATCHLIST_DIR) -> list[str]:
    watchlist_dir = ensure_watchlist_dir(directory)
    return sorted(path.name for path in watchlist_dir.glob("*.txt"))


def load_watchlist_file(file_name: str, directory: str = DEFAULT_WATCHLIST_DIR) -> str:
    file_path = ensure_watchlist_dir(directory) / _sanitize_watchlist_name(file_name)
    if not file_path.exists():
        return ""
    return file_path.read_text(encoding="utf-8")


def save_watchlist_file(file_name: str, file_text: str, directory: str = DEFAULT_WATCHLIST_DIR) -> Path:
    watchlist_dir = ensure_watchlist_dir(directory)
    safe_name = _sanitize_watchlist_name(file_name)
    if not safe_name.lower().endswith(".txt"):
        safe_name = f"{safe_name}.txt"

    file_path = watchlist_dir / safe_name
    normalized_lines = [line.rstrip() for line in file_text.splitlines()]
    file_path.write_text("\n".join(normalized_lines).strip() + "\n", encoding="utf-8")
    return file_path


def get_supported_indices() -> list[str]:
    return sorted(INDEX_DEFINITIONS.keys())


def resolve_name_fallback(symbol: str, current_name: str | None = None) -> str:
    """Resolve a readable company name for numeric or missing ticker names."""
    if current_name and current_name != symbol:
        return current_name
    if symbol in INDEX_CONSTITUENT_NAMES:
        return INDEX_CONSTITUENT_NAMES[symbol]
    clean_ticker = symbol.split(".")[0]
    if clean_ticker.isdigit():
        t_key = f"{clean_ticker}.T"
        if t_key in INDEX_CONSTITUENT_NAMES:
            return INDEX_CONSTITUENT_NAMES[t_key]
        search = _safe_get(lambda: yf.Search(symbol, max_results=1), None)
        quotes = getattr(search, "quotes", []) if search is not None else []
        if quotes and isinstance(quotes[0], dict):
            fallback = quotes[0].get("longname") or quotes[0].get("shortname")
            if fallback:
                INDEX_CONSTITUENT_NAMES[symbol] = fallback
                return fallback
        if symbol in NIKKEI_225_NAMES:
            return NIKKEI_225_NAMES[symbol]
        if t_key in NIKKEI_225_NAMES:
            return NIKKEI_225_NAMES[t_key]
    if symbol in NIKKEI_225_NAMES:
        return NIKKEI_225_NAMES[symbol]
    return current_name or symbol


@lru_cache(maxsize=16)
def load_index_constituents(index_name: str) -> list[str]:
    config = INDEX_DEFINITIONS.get(index_name)
    if not config:
        return []

    parser_type = config.get("parser", "table")
    if parser_type == "nasdaq_api":
        # Weekends and holidays have no weightings: walk back to the last trading day.
        # Without this the list fell to the 20 fallback symbols every weekend.
        for days_back in range(NASDAQ_INDEX_LOOKBACK_DAYS):
            try:
                post_data = dict(config.get("post_data", {}))
                if "tradeDate" not in post_data:
                    post_data["tradeDate"] = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")
                response = requests.post(
                    config["url"],
                    data=post_data,
                    headers={"User-Agent": "StockWatcher/2.0 (contact@stockwatcher.local)"},
                    timeout=15,
                )
                response.raise_for_status()
                payload = response.json()
                raw_items = payload.get("aaData", []) if isinstance(payload, dict) else []
                symbols = []
                for item in raw_items:
                    sym = str(item.get("Symbol") or "").strip().upper()
                    name = str(item.get("Name") or "").strip()
                    if sym and sym not in symbols:
                        symbols.append(sym)
                        if name:
                            INDEX_CONSTITUENT_NAMES[sym] = name
                if symbols:
                    return symbols
            except Exception:
                continue

        fallback = list(config.get("fallback_symbols", []))
        for sym, name in config.get("fallback_names", {}).items():
            INDEX_CONSTITUENT_NAMES[sym] = name
        return fallback

    if parser_type == "list":
        try:
            response = requests.get(
                config["url"],
                headers={"User-Agent": "StockWatcher/2.0 (contact@stockwatcher.local)"},
                timeout=15,
            )
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")
            symbols = []
            for li in soup.find_all("li"):
                text = li.text.strip()
                match = re.search(r"^(.*?),\s*([A-Z]{1,5})$", text)
                if match:
                    name = match.group(1).strip()
                    sym = match.group(2).strip().upper()
                    if sym not in symbols:
                        symbols.append(sym)
                        INDEX_CONSTITUENT_NAMES[sym] = name
            if symbols:
                return symbols
        except Exception:
            pass

        fallback = list(config.get("fallback_symbols", []))
        for sym, name in config.get("fallback_names", {}).items():
            INDEX_CONSTITUENT_NAMES[sym] = name
        return fallback

    try:
        response = requests.get(
            config["url"],
            headers={"User-Agent": "StockWatcher/2.0 (contact@stockwatcher.local)"},
            timeout=30,
        )
        response.raise_for_status()
        try:
            tables = pd.read_html(StringIO(response.text), flavor="lxml")
        except Exception:
            tables = pd.read_html(StringIO(response.text))
        constituents = tables[config["table_index"]]
        if config["ticker_column"] not in constituents.columns:
            fallback = list(config.get("fallback_symbols", []))
            for sym, name in config.get("fallback_names", {}).items():
                INDEX_CONSTITUENT_NAMES[sym] = name
            return fallback

        symbols = []
        suffix = config.get("suffix", "")
        name_col = config.get("name_column")
        has_name_col = bool(name_col and name_col in constituents.columns)

        for _, row in constituents.iterrows():
            raw_val = row.get(config["ticker_column"])
            if pd.isna(raw_val):
                continue
            raw_symbol = str(raw_val).strip().replace("\n", " ")
            if not raw_symbol or raw_symbol.lower() in ("nan", "none"):
                continue
            if raw_symbol.endswith(".0"):
                raw_symbol = raw_symbol[:-2]
            if suffix and not raw_symbol.endswith(suffix):
                symbol = raw_symbol + suffix
            else:
                symbol = raw_symbol
            symbols.append(symbol)

            if has_name_col:
                raw_name = str(row.get(name_col) or "").strip().replace("\n", " ")
                if raw_name and raw_name.lower() not in ("nan", "none"):
                    INDEX_CONSTITUENT_NAMES[symbol] = raw_name

        return symbols
    except Exception:
        fallback = list(config.get("fallback_symbols", []))
        for sym, name in config.get("fallback_names", {}).items():
            INDEX_CONSTITUENT_NAMES[sym] = name
        return fallback


def build_symbol_summary(symbol_or_name: str, symbol_mappings: dict[str, str] | None = None) -> dict[str, Any]:
    resolution = resolve_symbol(symbol_or_name, symbol_mappings)
    symbol = resolution["symbol"]

    if not symbol:
        return {
            "symbol": symbol_or_name,
            "name": symbol_or_name,
            "quote_type": "unknown",
            "is_etf": False,
            "input_name": symbol_or_name,
            "resolved": False,
            "resolution_note": "Kein passendes Boersensymbol gefunden.",
            "summary": "Der Eintrag konnte nicht in ein gueltiges Handelssymbol aufgeloest werden.",
            "insider_activity": {"headline": "Keine aktuellen Insiderdaten gefunden.", "items": []},
            "analyst_actions": {"headline": "Keine aktuellen Upgrade/Downgrade-Daten gefunden.", "items": []},
            "next_dates": [],
            "news": [],
        }

    ticker = yf.Ticker(symbol)
    info = _safe_get(lambda: ticker.get_info(), {})
    quote_type = str(info.get("quoteType") or "").lower()
    is_etf = quote_type == "etf"

    long_name = info.get("longName") or info.get("shortName") or INDEX_CONSTITUENT_NAMES.get(symbol) or symbol
    if long_name == symbol:
        long_name = resolve_name_fallback(symbol, long_name)

    return {
        "symbol": symbol,
        "name": long_name,
        "quote_type": quote_type or "unknown",
        "is_etf": is_etf,
        "input_name": symbol_or_name,
        "resolved": resolution["resolved"],
        "resolution_note": resolution["note"],
        "summary": _build_business_summary(info, is_etf),
        "insider_activity": _summarize_insider_activity(ticker, is_etf),
        "analyst_actions": _summarize_analyst_actions(ticker),
        "next_dates": _extract_next_dates(ticker, info, is_etf),
        "news": _summarize_news(ticker),
    }



def _summarize_technical_indicators(history: pd.DataFrame | None) -> dict[str, Any]:
    history = clean_price_history(history)
    if history is None or history.empty or len(history) < 26:
        return {"name": "Technische Indikatoren", "score": 0, "summary": "Nicht genug Kursdaten fuer Technische Indikatoren."}

    close = pd.to_numeric(history.get("Close"), errors="coerce")
    if close is None or close.isna().all():
        return {"name": "Technische Indikatoren", "score": 0, "summary": "Kursdaten nicht lesbar."}

    # RSI
    delta = close.diff()
    up, down = delta.copy(), delta.copy()
    up[up < 0] = 0
    down[down > 0] = 0
    roll_up = up.ewm(span=14).mean()
    roll_down = down.abs().ewm(span=14).mean()
    rs = roll_up / roll_down
    rsi = 100.0 - (100.0 / (1.0 + rs))
    current_rsi = float(rsi.iloc[-1]) if not pd.isna(rsi.iloc[-1]) else 50.0

    # MACD
    exp1 = close.ewm(span=12, adjust=False).mean()
    exp2 = close.ewm(span=26, adjust=False).mean()
    macd = exp1 - exp2
    signal = macd.ewm(span=9, adjust=False).mean()
    current_macd = float(macd.iloc[-1]) if not pd.isna(macd.iloc[-1]) else 0.0
    current_signal = float(signal.iloc[-1]) if not pd.isna(signal.iloc[-1]) else 0.0

    # Bollinger Bands
    ma20 = close.rolling(window=20).mean()
    std20 = close.rolling(window=20).std()
    upper_band = ma20 + (std20 * 2)
    lower_band = ma20 - (std20 * 2)
    current_close = float(close.iloc[-1])
    current_upper = float(upper_band.iloc[-1]) if not pd.isna(upper_band.iloc[-1]) else float('inf')
    current_lower = float(lower_band.iloc[-1]) if not pd.isna(lower_band.iloc[-1]) else 0.0

    score = 0
    parts = []

    # Evaluate RSI
    if current_rsi < 30:
        score += 4
        parts.append(f"RSI: {current_rsi:.1f} (Ueberverkauft)")
    elif current_rsi > 70:
        score -= 4
        parts.append(f"RSI: {current_rsi:.1f} (Ueberkauft)")
    else:
        parts.append(f"RSI: {current_rsi:.1f}")

    # Evaluate MACD
    if current_macd > current_signal:
        score += 3
        parts.append("MACD: Bullisch")
    else:
        score -= 1
        parts.append("MACD: Baerisch")

    # Evaluate Bollinger
    if current_close < current_lower:
        score += 3
        parts.append("Bollinger: Unteres Band")
    elif current_close > current_upper:
        score -= 3
        parts.append("Bollinger: Oberes Band")

    score = max(-8, min(10, score))
    summary = " | ".join(parts)
    return {"name": "Technische Indikatoren", "score": score, "summary": summary}


# ── Macro Overlay Cache ──────────────────────────────────────────────────────
# SPY and VIX data are loaded ONCE per run and reused for all symbols.
_macro_cache_lock = threading.Lock()
_macro_multiplier_cache: dict[str, Any] = {}
_MACRO_CACHE_TTL = 3600  # 1 hour


def _get_macro_multiplier() -> float:
    """Compute the macro multiplier once and cache for all symbols."""
    global _macro_multiplier_cache
    now = time.time()
    with _macro_cache_lock:
        if _macro_multiplier_cache and (now - _macro_multiplier_cache.get("timestamp", 0)) < _MACRO_CACHE_TTL:
            return _macro_multiplier_cache.get("multiplier", 1.0)

    try:
        spy = _safe_dataframe(lambda: yf.Ticker("SPY").history(period="1y"))
        vix = _safe_dataframe(lambda: yf.Ticker("^VIX").history(period="1mo"))

        multiplier = 1.0

        if spy is not None and not spy.empty and len(spy) >= 200:
            spy_close = float(spy["Close"].iloc[-1])
            spy_ma200 = float(spy["Close"].tail(200).mean())
            if spy_close > spy_ma200:
                multiplier *= 1.1
            else:
                multiplier *= 0.8

        if vix is not None and not vix.empty:
            vix_close = float(vix["Close"].iloc[-1])
            if vix_close > 25:
                multiplier *= 0.9

        with _macro_cache_lock:
            _macro_multiplier_cache = {"multiplier": multiplier, "timestamp": now}
        return multiplier
    except Exception:
        return 1.0


def _apply_macro_overlay(score: int) -> int:
    """Scale a score by the macro regime.

    A favourable regime (multiplier > 1) strengthens positive scores and softens
    negative ones; an unfavourable regime (multiplier < 1) dampens positive scores
    and makes negative scores more negative. Dividing negative scores keeps the
    direction consistent: previously a bear market made negative scores less negative.
    """
    multiplier = _get_macro_multiplier()
    if multiplier <= 0:
        return int(score)
    if score >= 0:
        return int(round(score * multiplier))
    return int(round(score / multiplier))


# ── Brodel 2.0 ────────────────────────────────────────────────────────────────
# Brodel 1.0 adds the ten component scores as they are. Brodel 2.0 reweights them
# based on the snapshot study (Nov 2026): fundamentals up, analyst price targets and
# the short-term price/technical rules down, EPS revisions as an up/down ratio instead
# of a net count, plus a share buyback component. 1.0 stays available for comparison.
BRODEL_V1_MAX_POINTS: dict[str, int] = {
    "EPS-Revisionen": 15,
    "Kursziele & Konsens": 15,
    "Preis/Volumen": 10,
    "News-Sentiment": 15,
    "Event-Druck": 5,
    "Insider-Aktivitaet": 10,
    "Short Interest": 5,
    "Relative Staerke": 5,
    "Fundamentale Bewertung": 10,
    "Technische Indikatoren": 10,
}
BUYBACK_COMPONENT_NAME = "Aktienrueckkauf"
BRODEL_V2_MAX_POINTS: dict[str, int] = {
    "EPS-Revisionen": 15,
    "Kursziele & Konsens": 5,
    "Preis/Volumen": 5,
    "News-Sentiment": 15,
    "Event-Druck": 5,
    "Insider-Aktivitaet": 10,
    "Short Interest": 5,
    "Relative Staerke": 5,
    "Fundamentale Bewertung": 15,
    "Technische Indikatoren": 5,
    BUYBACK_COMPONENT_NAME: 5,
}
_EPS_COUNT_PATTERN = re.compile(r"(\d+) hoch, (\d+) runter")


def eps_revision_ratio_points(up: int, down: int) -> int:
    """Brodel 2.0 EPS rule: share of upward revisions instead of the net count.

    The net count gave large companies with many analysts almost always full points.
    """
    total = up + down
    if total < 2:
        return 0
    ratio = up / total
    if ratio >= 0.8:
        return 15
    if ratio >= 0.65:
        return 10
    if ratio >= 0.5:
        return 5
    if ratio <= 0.35:
        return -5
    return 0


def _eps_counts(component: dict[str, Any]) -> tuple[int, int] | None:
    if isinstance(component.get("up"), (int, float)) and isinstance(component.get("down"), (int, float)):
        return int(component["up"]), int(component["down"])
    match = _EPS_COUNT_PATTERN.search(str(component.get("summary") or ""))
    if match:
        return int(match.group(1)), int(match.group(2))
    return None


def buyback_points(share_change: float | None) -> int:
    """Points for the one-year change of the share count (negative = buyback)."""
    if share_change is None:
        return 0
    if share_change <= -0.03:
        return 5
    if share_change <= -0.01:
        return 3
    if share_change >= 0.05:
        return -2
    return 0


SHARE_CHANGE_PLAUSIBLE = 0.5


def _summarize_share_buyback(ticker: yf.Ticker, is_etf: bool) -> dict[str, Any]:
    """Share count today versus one year ago. Shrinking share counts (buybacks) score high."""
    name = BUYBACK_COMPONENT_NAME
    if is_etf:
        return {"name": name, "score": 0, "summary": "Nicht relevant fuer ETFs."}
    start = (pd.Timestamp.utcnow().tz_localize(None) - pd.Timedelta(days=430)).strftime("%Y-%m-%d")
    shares = _safe_get(lambda: ticker.get_shares_full(start=start), None)
    if shares is None or not isinstance(shares, pd.Series) or shares.empty:
        return {"name": name, "score": 0, "summary": "Keine Aktienanzahl-Historie verfuegbar."}
    series = pd.to_numeric(shares, errors="coerce").dropna()
    series = series[series > 0]
    if series.empty:
        return {"name": name, "score": 0, "summary": "Keine Aktienanzahl-Historie verfuegbar."}
    index = pd.to_datetime(series.index)
    if getattr(index, "tz", None) is not None:
        index = index.tz_convert(None)
    series.index = index
    series = series.sort_index()
    latest_day = series.index[-1]
    recent = series[series.index >= latest_day - pd.Timedelta(days=30)]
    year_ago = series[(series.index >= latest_day - pd.Timedelta(days=400)) & (series.index <= latest_day - pd.Timedelta(days=330))]
    if recent.empty or year_ago.empty:
        return {"name": name, "score": 0, "summary": "Aktienanzahl-Historie zu kurz fuer einen Jahresvergleich."}
    # Medians smooth out single-day data glitches in the Yahoo share count
    change = float(recent.median() / year_ago.median() - 1.0)
    if abs(change) > SHARE_CHANGE_PLAUSIBLE:
        # Splits, reverse splits and Yahoo glitches (KLAC jumped from 132 to 1300 million shares)
        return {"name": name, "score": 0, "summary": f"Aktienanzahl 12M: {change * 100:+.0f}% - unplausibel (Split oder Datenfehler), nicht bewertet."}
    score = buyback_points(change)
    summary = f"Aktienanzahl 12M: {change * 100:+.1f}%"
    if score >= 3:
        summary += " - Rueckkauf (bullisch)"
    elif score < 0:
        summary += " - Verwaesserung durch neue Aktien"
    return {"name": name, "score": score, "summary": summary, "share_change": round(change, 4)}


def compute_brodel_v2_breakdown(
    breakdown: dict[str, Any],
    buyback: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Translate the Brodel 1.0 component scores into Brodel 2.0 points.

    Works for fresh results and for stored snapshots (EPS counts are parsed from the
    summary there). Without buyback data the buyback component scores 0.
    """
    result: dict[str, dict[str, Any]] = {}
    for name, max_v2 in BRODEL_V2_MAX_POINTS.items():
        if name == BUYBACK_COMPONENT_NAME:
            continue
        component = breakdown.get(name) if isinstance(breakdown, dict) else None
        if not isinstance(component, dict):
            result[name] = {"name": name, "score": 0}
            continue
        raw = component.get("score") or 0
        if name == "EPS-Revisionen":
            counts = _eps_counts(component)
            points = eps_revision_ratio_points(*counts) if counts else 0
        else:
            points = int(round(raw * max_v2 / BRODEL_V1_MAX_POINTS[name]))
        result[name] = {"name": name, "score": points}
    if isinstance(buyback, dict):
        result[BUYBACK_COMPONENT_NAME] = dict(buyback)
    else:
        result[BUYBACK_COMPONENT_NAME] = {"name": BUYBACK_COMPONENT_NAME, "score": 0, "summary": "Keine Rueckkauf-Daten im Snapshot."}
    return result


def _sum_v2_points(item: dict[str, Any]) -> int:
    points = sum(int(component.get("score", 0) or 0) for component in item["signal_breakdown_v2"].values())
    return max(-30, min(points, 100))


def ensure_brodel_v2(item: dict[str, Any]) -> dict[str, Any]:
    """Normalise Brodel 2.0 of a stored item.

    Items that carry 2.0 points get their sum, because older snapshots stored the score with a
    macro overlay that differed between run groups. Items with 1.0 only get an estimate
    without buyback data.
    """
    if not isinstance(item, dict):
        return item
    if isinstance(item.get("signal_breakdown_v2"), dict) and item["signal_breakdown_v2"]:
        item["brodel_score_v2"] = _sum_v2_points(item)
        return item
    if "brodel_score_v2" in item:
        return item
    if not isinstance(item.get("signal_breakdown"), dict) or not item["signal_breakdown"]:
        return item  # nothing to recompute from; primary_score falls back to 1.0
    v2_breakdown = compute_brodel_v2_breakdown(item.get("signal_breakdown") or {})
    raw = sum(component["score"] for component in v2_breakdown.values())
    item["signal_breakdown_v2"] = v2_breakdown
    item["brodel_score_v2"] = max(-30, min(int(raw), 100))
    item["brodel_v2_estimated"] = True
    return item


def primary_score(item: dict[str, Any]) -> int:
    """The score used for ranking: Brodel 2.0 without macro overlay, falling back to 1.0 for old data."""
    if isinstance(item.get("signal_breakdown_v2"), dict) and item["signal_breakdown_v2"]:
        return _sum_v2_points(item)
    value = item.get("brodel_score_v2", item.get("brodel_score", 0))
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


MOMENTUM_MIN_DAYS = 200
MOMENTUM_SKIP_DAYS = 21


def momentum_12_1(history: pd.DataFrame | None) -> float | None:
    """Return of the last year without the latest month (the last month tends to reverse)."""
    if history is None or history.empty or len(history) < MOMENTUM_MIN_DAYS:
        return None
    close = pd.to_numeric(history["Close"], errors="coerce").dropna()
    if len(close) < MOMENTUM_MIN_DAYS:
        return None
    start = float(close.iloc[0])
    return float(close.iloc[-MOMENTUM_SKIP_DAYS - 1]) / start - 1 if start > 0 else None


def fcf_to_debt(free_cashflow: float | None, total_debt: float | None) -> float | None:
    """Free cashflow per unit of debt. Independent of the book equity, which buybacks can push below zero."""
    if free_cashflow is None or total_debt is None:
        return None
    return free_cashflow / max(total_debt, 1.0)  # no debt: the cashflow itself, ranks at the top


def free_cashflow_in_market_currency(info: dict[str, Any]) -> float | None:
    """Free cashflow in the currency of the market cap.

    Yahoo reports it in the currency of the financial statements (TSM: TWD) and the market cap in the
    main quote currency (USD, for London GBP). None without an exchange rate: no value beats a wrong one.
    """
    free_cashflow = _safe_float(info.get("freeCashflow"))
    reported, quoted = info.get("financialCurrency"), info.get("currency")
    if free_cashflow is None or not reported or not quoted:
        return free_cashflow
    reported, quoted = quote_currency_units(reported)[0], quote_currency_units(quoted)[0]
    if reported == quoted:
        return free_cashflow
    import insider_sources

    reported_rate, quoted_rate = insider_sources.usd_per_unit(reported), insider_sources.usd_per_unit(quoted)
    return free_cashflow * reported_rate / quoted_rate if reported_rate and quoted_rate else None


PINNED_PRICE_DAYS = 30
PINNED_PRICE_RANGE = 0.025  # 25.12.2026: six stocks of the watchlist were below 1.9 %, the next one at 3.0 %


def is_price_pinned(history: pd.DataFrame | None) -> bool:
    """True when 30 trading days moved less than 2.5 % from low to high close.

    A normal stock never trades that quietly. The price sticks to a cash takeover offer: hardly any
    gain left, a large loss if the deal fails.
    """
    if history is None or history.empty or "Close" not in history:
        return False
    close = pd.to_numeric(history["Close"], errors="coerce").dropna().iloc[-PINNED_PRICE_DAYS:]
    if len(close) < PINNED_PRICE_DAYS or close.nunique() < 5 or close.min() <= 0:
        return False  # a flat line is missing trading or stale data, not an offer
    return bool(close.max() / close.min() - 1 < PINNED_PRICE_RANGE)


def collect_v3_factors(
    symbol: str,
    info: dict[str, Any],
    history: pd.DataFrame | None,
    eps_signal: dict[str, Any],
    buyback_signal: dict[str, Any],
    insider_signal: dict[str, Any],
    is_etf: bool,
) -> dict[str, Any] | None:
    """Raw values for Brodel 3.0. The ranks are computed later across the whole watchlist."""
    if is_etf:
        return None
    up, down = eps_signal.get("up") or 0, eps_signal.get("down") or 0
    free_cashflow = _safe_float(info.get("freeCashflow"))
    market_cashflow = free_cashflow_in_market_currency(info)
    market_cap = _safe_float(info.get("marketCap"))
    from brodel_v3 import eps_up_ratio
    import finnhub_cache

    import insider_sources

    insider, insider_source = None, None
    if str(symbol).startswith("^"):
        pass  # indices have no insiders
    elif insider_sources.market_of(symbol) == "US":  # SEC Form 4 via Finnhub or Yahoo
        insider = insider_signal.get("buy_value_usd")
        if insider is None:
            insider = finnhub_cache.get_insider_buy_value(str(symbol).replace(".", "-"))
        insider_source = "Finnhub/Yahoo" if insider is not None else None
    else:
        # Yahoo's fallback value is in the currency of its table, not USD, despite the field name
        insider, insider_source = insider_sources.insider_value_usd(symbol, info, insider_signal.get("buy_value_usd"))
    return {
        "profit_margin": _safe_float(info.get("profitMargins")),
        "operating_margin": _safe_float(info.get("operatingMargins")),
        "return_on_assets": _safe_float(info.get("returnOnAssets")),
        "fcf_to_debt": fcf_to_debt(free_cashflow, _safe_float(info.get("totalDebt"))),
        "forward_pe": _safe_float(info.get("forwardPE")),
        "fcf_yield": market_cashflow / market_cap if market_cashflow is not None and market_cap else None,
        "momentum_12_1": momentum_12_1(history),
        "eps_up": up,
        "eps_down": down,
        "eps_up_ratio": eps_up_ratio(up, down),
        "share_change": buyback_signal.get("share_change"),
        "insider_source": insider_source,
        "insider_buy_usd": insider,
    }


def recent_split_bars(history: pd.DataFrame | None, days: int = 30) -> list[list[Any]] | None:
    """[day, open, close, split ratio] of the last ``days`` trading days, only when a split is among them."""
    if history is None or history.empty or not {"Open", "Close", "Stock Splits"} <= set(history.columns):
        return None
    recent = history.tail(days)
    ratios = recent["Stock Splits"].fillna(0)
    if not ((ratios > 0) & (ratios != 1)).any():
        return None
    return [[pd.Timestamp(day).date().isoformat(), round(float(row["Open"]), 6), round(float(row["Close"]), 6), float(ratio)]
            for (day, row), ratio in zip(recent.iterrows(), ratios) if pd.notna(row["Open"]) and pd.notna(row["Close"])]


def build_symbol_signal_monitor(symbol_or_name: str, symbol_mappings: dict[str, str] | None = None) -> dict[str, Any]:
    resolution = resolve_symbol(symbol_or_name, symbol_mappings)
    symbol = resolution["symbol"]

    if not symbol:
        return {
            "symbol": symbol_or_name,
            "name": symbol_or_name,
            "input_name": symbol_or_name,
            "resolved": False,
            "resolution_note": "Kein passendes Boersensymbol gefunden.",
            "brodel_score": 0,
            "brodel_score_v2": 0,
            "signal_items": ["Kein gueltiges Symbol verfuegbar."],
            "signal_breakdown": {},
        }

    ticker = yf.Ticker(symbol)
    info = _safe_get(lambda: ticker.get_info(), {})
    quote_type = str(info.get("quoteType") or "").lower()
    name = info.get("longName") or info.get("shortName") or INDEX_CONSTITUENT_NAMES.get(symbol) or symbol
    if name == symbol:
        name = resolve_name_fallback(symbol, name)
    history = clean_price_history(_safe_dataframe(lambda: ticker.history(period="1y", auto_adjust=False)))

    eps_revision_signal = _summarize_eps_revisions(ticker)
    price_target_signal = _summarize_price_targets(ticker, info, history)
    price_volume_signal = _summarize_price_volume(history)
    news_signal = _summarize_news_intensity(ticker)
    event_signal = _summarize_event_pressure(ticker, info)
    insider_signal = _summarize_insider_signal(ticker, quote_type == "etf")
    short_interest_signal = _summarize_short_interest(info, history)
    relative_strength_signal = _summarize_relative_strength(history, symbol)
    fundamental_signal = _summarize_fundamentals(ticker, info)
    technical_signal = _summarize_technical_indicators(history)
    buyback_signal = _summarize_share_buyback(ticker, quote_type == "etf")

    signal_components = [
        eps_revision_signal,
        price_target_signal,
        price_volume_signal,
        news_signal,
        event_signal,
        insider_signal,
        short_interest_signal,
        relative_strength_signal,
        fundamental_signal,
        technical_signal,
    ]

    raw_score = sum(component["score"] for component in signal_components)
    macro_adjusted_score = _apply_macro_overlay(raw_score)
    brodel_score = max(-30, min(macro_adjusted_score, 100))
    signal_breakdown = {component["name"]: component for component in signal_components}
    v2_breakdown = compute_brodel_v2_breakdown(signal_breakdown, buyback_signal)
    v2_raw = sum(component["score"] for component in v2_breakdown.values())
    # no macro overlay: it differs between run groups of one day and would make their scores incomparable
    brodel_score_v2 = max(-30, min(int(v2_raw), 100))
    signal_items = [component["summary"] for component in signal_components if component["summary"]]
    if buyback_signal.get("summary"):
        signal_items.append(buyback_signal["summary"])
    price_pinned = quote_type != "etf" and is_price_pinned(history)
    if price_pinned:
        signal_items.append("Achtung: Kurs seit 30 Handelstagen fast unverändert, vermutlich ein Übernahmeangebot. "
                            "Kaum Gewinn möglich, der Paper-Bot kauft nicht.")

    split_bars = recent_split_bars(history)
    return {
        **({"split_bars": split_bars} if split_bars else {}),  # the paper bot converts its stock-list average with it
        "symbol": symbol,
        "name": name,
        "input_name": symbol_or_name,
        "resolved": resolution["resolved"],
        "resolution_note": resolution["note"],
        "sector": str(info.get("sector") or info.get("category") or "Unbekannt"),
        "industry": str(info.get("industry") or info.get("fundFamily") or "Unbekannt"),
        "brodel_score": brodel_score,
        "brodel_score_v2": brodel_score_v2,
        "signal_items": signal_items,
        "signal_breakdown": signal_breakdown,
        "signal_breakdown_v2": v2_breakdown,
        "factors_v3": collect_v3_factors(symbol, info, history, eps_revision_signal, buyback_signal, insider_signal, quote_type == "etf"),
        "next_earnings": event_signal.get("next_earnings"),
        "price_pinned": price_pinned,  # probable takeover offer: the paper bot does not buy and sells
        "last_close": _get_current_price(info, history),  # the paper bot checks Tokyo lot costs with it
    }


NASDAQ_INDEX_LOOKBACK_DAYS = 6
RUN_ROTATION_STRIDE = 350

# Nightly update in five groups of at most ~280 symbols, each after its exchanges closed
# (Yahoo blocks a run after roughly 280 to 400 symbols).
RUN_GROUPS = ("asia", "europe", "america-1", "america-2", "america-3")
ASIA_SUFFIXES = {"T", "NS", "BO", "HK", "AX", "KS", "KQ", "SS", "SZ", "TW", "TWO", "SI", "JK", "KL", "BK", "NZ"}
EUROPE_SUFFIXES = {
    "DE", "F", "MU", "DU", "HM", "BE", "HA", "SG", "XC", "L", "IL", "PA", "SW", "VX", "AS", "MI", "MC",
    "HE", "BR", "VI", "ST", "CO", "OL", "LS", "IR", "WA", "AT", "PR", "BD", "IS", "LU",
}
INDEX_REGIONS = {"^N225": "asia", "^NSEI": "asia", "^HSI": "asia", "^GDAXI": "europe", "^STOXX50E": "europe", "^FTSE": "europe"}


def symbol_region(symbol: str | None) -> str:
    """asia, europe or america (also the default for US symbols, indices and unknown suffixes)."""
    value = str(symbol or "").upper()
    if value in INDEX_REGIONS:
        return INDEX_REGIONS[value]
    if "." not in value:
        return "america"
    suffix = value.rsplit(".", 1)[1]
    if suffix in ASIA_SUFFIXES:
        return "asia"
    if suffix in EUROPE_SUFFIXES:
        return "europe"
    return "america"


def run_group(symbol: str | None) -> str:
    """Stable run group; American symbols are split into three parts by a hash of the symbol."""
    region = symbol_region(symbol)
    if region != "america":
        return region
    part = int(hashlib.md5(str(symbol or "").upper().encode("utf-8")).hexdigest(), 16) % 3
    return f"america-{part + 1}"


def entry_symbol(entry: str, symbol_mappings: dict[str, str] | None = None) -> str:
    return resolve_symbol(entry, symbol_mappings)["symbol"] or entry


def select_group_entries(entries: list[str], group: str, symbol_mappings: dict[str, str] | None = None) -> list[str]:
    if group == "all":
        return list(entries)
    if group not in RUN_GROUPS:
        raise ValueError(f"Unbekannte Gruppe {group!r}, erlaubt: all, {', '.join(RUN_GROUPS)}")
    return [entry for entry in entries if run_group(entry_symbol(entry, symbol_mappings)) == group]


def rotate_entries(entries: list[str], now: datetime | None = None, stride: int = RUN_ROTATION_STRIDE) -> list[str]:
    """Start every run at a different point of the watchlist.

    Yahoo blocks a run after roughly 350 symbols. With a fixed order the same back part of the
    list never got data. Two runs per day (morning, afternoon) each move the start by ``stride``,
    so every symbol is near the front at least every two days.
    """
    if not entries:
        return entries
    now = now or datetime.now(timezone.utc)
    run_index = now.toordinal() * 2 + (1 if now.hour >= 12 else 0)
    offset = (run_index * stride) % len(entries)
    return entries[offset:] + entries[:offset]


def retry_missing_price_items(
    results: list[dict[str, Any]],
    symbol_mappings: dict[str, str] | None = None,
    max_workers: int = 2,
    pause_seconds: float = 30.0,
    time_budget_seconds: float = 480.0,
    builder: Any = None,
    sleep: Any = time.sleep,
    clock: Any = time.monotonic,
) -> tuple[list[dict[str, Any]], int, int]:
    """Fetch entries again whose price history came back empty (Yahoo throttling).

    Runs once after a pause with fewer threads and a time budget, so the nightly job stays within
    its timeout. Entries still without data get ``data_missing=True``.
    Returns (results, number retried, number recovered).
    """
    builder = builder or build_symbol_signal_monitor
    missing = [
        index for index, item in enumerate(results)
        if item.get("signal_breakdown") and not snapshot_store.item_has_price_data(item)
    ]
    if not missing:
        return results, 0, 0
    sleep(pause_seconds)
    deadline = clock() + time_budget_seconds
    output = list(results)

    def _refetch(index: int) -> tuple[int, dict[str, Any] | None]:
        if clock() > deadline:
            return index, None
        entry = results[index].get("input_name") or results[index].get("symbol")
        try:
            return index, builder(entry, symbol_mappings)
        except Exception:
            return index, None

    recovered = 0
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        for index, fresh in executor.map(_refetch, missing):
            if fresh is not None and snapshot_store.item_has_price_data(fresh):
                output[index] = fresh
                recovered += 1
    for index in missing:
        if not snapshot_store.item_has_price_data(output[index]):
            output[index] = {**output[index], "data_missing": True}
    return output, len(missing), recovered


def load_symbol_mappings(file_path: str = DEFAULT_MAPPING_FILE) -> dict[str, str]:
    path = Path(file_path)
    if not path.exists():
        return {}
    return parse_symbol_mappings(path.read_text(encoding="utf-8"))


def parse_symbol_mappings(mapping_text: str) -> dict[str, str]:
    mappings: dict[str, str] = {}
    for raw_line in mapping_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        raw_name, raw_symbol = line.split("=", 1)
        name = raw_name.strip()
        symbol = raw_symbol.strip().upper()
        if not name or not symbol:
            continue
        mappings[_normalize_text(name)] = symbol
    return mappings


def _sanitize_watchlist_name(file_name: str) -> str:
    base_name = Path(file_name.strip() or "watchlist").name
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", base_name)
    return sanitized.strip("._") or "watchlist.txt"


def _match_index_alias(value: str) -> str | None:
    normalized = value.strip().upper()
    for index_name, config in INDEX_DEFINITIONS.items():
        aliases = {alias.upper() for alias in config.get("aliases", set())}
        if normalized in aliases:
            return index_name
    return None


def _looks_like_index_candidate(value: str) -> bool:
    normalized = value.strip().upper()
    if normalized.startswith("^"):
        return True

    keywords = ("INDEX", "DAX", "DOW", "NASDAQ", "S&P", "FTSE", "MDAX", "TECDAX", "CAC", "NIKKEI", "SOX", "PHLX", "NBI", "BIOTECH", "SEMICONDUCTOR")
    return any(keyword in normalized for keyword in keywords)


def resolve_symbol(symbol_or_name: str, symbol_mappings: dict[str, str] | None = None) -> dict[str, Any]:
    candidate = symbol_or_name.strip()
    if not candidate:
        return {"symbol": None, "resolved": False, "note": "Leerer Eintrag."}

    if symbol_mappings:
        mapped_symbol = symbol_mappings.get(_normalize_text(candidate))
        if mapped_symbol:
            return {
                "symbol": mapped_symbol,
                "resolved": True,
                "note": f"Manuelles Mapping auf '{mapped_symbol}'.",
            }

    if _looks_like_symbol(candidate):
        return {
            "symbol": candidate.upper(),
            "resolved": candidate.upper() != candidate,
            "note": "Direkt als Symbol interpretiert.",
        }

    search = _safe_get(lambda: yf.Search(candidate, max_results=10), None)
    quotes = getattr(search, "quotes", []) if search is not None else []
    best_match = _pick_best_quote_match(candidate, quotes)
    if best_match is None:
        return {"symbol": None, "resolved": False, "note": "Yahoo-Finance-Suche lieferte keinen Treffer."}

    name = best_match.get("shortname") or best_match.get("longname") or best_match.get("symbol")
    return {
        "symbol": str(best_match.get("symbol") or "").upper() or None,
        "resolved": True,
        "note": f"Als '{name}' aufgeloest.",
    }


def _looks_like_symbol(candidate: str) -> bool:
    candidate = candidate.strip()
    if not re.fullmatch(r"[A-Za-z0-9.\-^=]{1,15}", candidate):
        return False

    has_letter = any(character.isalpha() for character in candidate)
    if not has_letter:
        return True

    # Treat mixed-case words like company names as search terms, not as ticker symbols.
    return candidate.upper() == candidate or any(character in candidate for character in ".-^=")


def _pick_best_quote_match(candidate: str, quotes: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not quotes:
        return None

    normalized_candidate = _normalize_text(candidate)
    allowed_types = {"equity", "etf"}
    best_item: dict[str, Any] | None = None
    best_score = -1

    for item in quotes:
        quote_type = str(item.get("quoteType") or "").lower()
        if quote_type not in allowed_types:
            continue

        symbol = str(item.get("symbol") or "")
        short_name = str(item.get("shortname") or item.get("longname") or "")
        score = 0

        normalized_name = _normalize_text(short_name)
        normalized_symbol = _normalize_text(symbol)

        if normalized_name == normalized_candidate:
            score += 100
        elif normalized_candidate and normalized_candidate in normalized_name:
            score += 60

        if normalized_symbol == normalized_candidate:
            score += 120

        if quote_type == "equity":
            score += 10
        if quote_type == "etf":
            score += 8

        exchange = str(item.get("exchange") or "")
        if exchange in {"NMS", "NYQ", "ASE", "LSE", "GER", "FRA", "AMS", "MIL", "ASX", "KOE"}:
            score += 5

        base_symbol = symbol.split(".", 1)[0]
        if base_symbol.isalpha():
            score += 8
        if symbol and symbol[0].isdigit():
            score -= 20
        if symbol.endswith(".AX"):
            score += 4

        if score > best_score:
            best_item = item
            best_score = score

    return best_item


def _normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _extract_first_date(value: str) -> datetime | None:
    match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", value)
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y-%m-%d")
    except ValueError:
        return None


def _build_business_summary(info: dict[str, Any], is_etf: bool) -> str:
    parts: list[str] = []

    if is_etf:
        category = info.get("category") or info.get("fundFamily")
        if category:
            parts.append(f"ETF-Schwerpunkt: {category}")
    else:
        sector = info.get("sector")
        industry = info.get("industry")
        if sector and industry:
            parts.append(f"Sektor: {sector}, Branche: {industry}")
        elif sector:
            parts.append(f"Sektor: {sector}")

    country = info.get("country")
    currency = info.get("currency")
    if country and currency:
        parts.append(f"Markt: {country} ({currency})")
    elif country:
        parts.append(f"Markt: {country}")

    business_summary = info.get("longBusinessSummary")
    if business_summary:
        snippet = business_summary.strip().replace("\n", " ")
        parts.append(snippet[:240] + ("..." if len(snippet) > 240 else ""))

    return " | ".join(parts) if parts else "Keine Stammdaten verfugbar."


def _summarize_insider_activity(ticker: yf.Ticker, is_etf: bool) -> dict[str, Any]:
    if is_etf:
        return {
            "headline": "Insiderkaeufe sind fuer ETFs in der Regel nicht relevant.",
            "items": [],
        }

    purchases = _safe_dataframe(lambda: ticker.get_insider_purchases())
    transactions = _safe_dataframe(lambda: ticker.get_insider_transactions())

    items: list[str] = []

    if purchases is not None and not purchases.empty:
        recent = purchases.head(5)
        for _, row in recent.iterrows():
            title = _clean_scalar(row.get("Insider")) or _clean_scalar(row.get("insider")) or "Insider"
            shares = _clean_scalar(row.get("Shares")) or _clean_scalar(row.get("shares")) or "n/a"
            value = _clean_scalar(row.get("Value")) or _clean_scalar(row.get("value")) or "n/a"
            items.append(f"{title}: Shares {shares}, Value {value}")

    if not items and transactions is not None and not transactions.empty:
        normalized = transactions.copy()
        columns = {str(column).lower(): column for column in normalized.columns}
        text_columns = [
            columns.get("text"),
            columns.get("insider"),
            columns.get("owner"),
        ]
        transaction_column = columns.get("transaction") or columns.get("startdate")

        for _, row in normalized.head(5).iterrows():
            fragments = []
            for column in text_columns:
                if not column:
                    continue
                cleaned = _clean_scalar(row.get(column))
                if cleaned:
                    fragments.append(cleaned)
            if transaction_column:
                cleaned = _clean_scalar(row.get(transaction_column))
                if cleaned:
                    fragments.append(cleaned)
            if fragments:
                items.append(" | ".join(fragments))

    headline = "Keine aktuellen Insiderdaten gefunden."
    if items:
        headline = f"{len(items)} relevante Insider-Hinweise gefunden."

    return {
        "headline": headline,
        "items": items,
    }


def _summarize_analyst_actions(ticker: yf.Ticker) -> dict[str, Any]:
    upgrades = _safe_dataframe(lambda: ticker.get_upgrades_downgrades())
    if upgrades is None or upgrades.empty:
        return {
            "headline": "Keine aktuellen Upgrade/Downgrade-Daten gefunden.",
            "items": [],
        }

    cutoff = pd.Timestamp.now(tz="UTC").tz_localize(None) - pd.Timedelta(days=DEFAULT_ANALYST_LOOKBACK_DAYS)
    frame = upgrades.copy()
    frame.index = pd.to_datetime(frame.index, errors="coerce")
    frame = frame[frame.index.notna()]
    recent = frame[frame.index >= cutoff].sort_index(ascending=False).head(5)

    if recent.empty:
        return {
            "headline": f"Keine Upgrade/Downgrade-Aenderungen in den letzten {DEFAULT_ANALYST_LOOKBACK_DAYS} Tagen.",
            "items": [],
        }

    items = []
    for date_value, row in recent.iterrows():
        recommendation_type = _format_analyst_action(_get_row_value(row, "action"))
        items.append(
            " | ".join(
                [
                    date_value.strftime("%Y-%m-%d"),
                    recommendation_type,
                    str(_get_row_value(row, "firm") or "Unbekannte Firma"),
                    f"{_get_row_value(row, 'fromGrade') or 'n/a'} -> {_get_row_value(row, 'toGrade') or 'n/a'}",
                ]
            )
        )

    return {
        "headline": f"{len(items)} aktuelle Analysten-Aenderungen gefunden.",
        "items": items,
    }


def _extract_next_dates(ticker: yf.Ticker, info: dict[str, Any], is_etf: bool) -> list[str]:
    dates: list[str] = []
    today = datetime.utcnow().date()

    earnings_dates = _safe_dataframe(lambda: ticker.get_earnings_dates(limit=3))
    if earnings_dates is not None and not earnings_dates.empty:
        earnings_dates.index = pd.to_datetime(earnings_dates.index, errors="coerce")
        for dt_value in earnings_dates.index[:3]:
            if pd.notna(dt_value) and dt_value.date() >= today:
                dates.append(f"Earnings: {dt_value.strftime('%Y-%m-%d')}")

    calendar = _safe_get(lambda: ticker.get_calendar(), {})
    if isinstance(calendar, dict):
        for label, raw_value in calendar.items():
            if not _is_relevant_calendar_label(str(label)):
                continue
            formatted = _format_date_value(raw_value)
            parsed_date = _extract_first_date(formatted or "") if formatted else None
            if formatted and parsed_date is not None and parsed_date.date() >= today:
                dates.append(f"{label}: {formatted}")

    for label, field_name in (("Ex-Dividende", "exDividendDate"), ("Dividende", "dividendDate")):
        formatted = _format_date_value(info.get(field_name))
        parsed_date = _extract_first_date(formatted or "") if formatted else None
        if formatted and parsed_date is not None and parsed_date.date() >= today:
            dates.append(f"{label}: {formatted}")

    if is_etf and not dates:
        dates.append("Keine naechsten ETF-Termine verfugbar.")

    return _dedupe_preserve_order(dates)[:6]


def _summarize_news(ticker: yf.Ticker) -> list[dict[str, str]]:
    news_items = _safe_get(lambda: ticker.get_news(count=DEFAULT_NEWS_ITEMS), [])
    summaries: list[dict[str, str]] = []

    if not isinstance(news_items, list):
        return summaries

    for item in news_items[:DEFAULT_NEWS_ITEMS]:
        if not isinstance(item, dict):
            continue

        title = item.get("title") or item.get("content", {}).get("title")
        publisher = item.get("publisher") or item.get("content", {}).get("provider", {}).get("displayName")
        published_at = item.get("providerPublishTime") or item.get("content", {}).get("pubDate")
        date_text = _format_date_value(published_at)
        url = (
            item.get("canonicalUrl", {}).get("url")
            or item.get("clickThroughUrl", {}).get("url")
            or item.get("content", {}).get("canonicalUrl", {}).get("url")
            or item.get("content", {}).get("clickThroughUrl", {}).get("url")
        )

        if title and url:
            summaries.append(
                {
                    "title": str(title),
                    "publisher": str(publisher or ""),
                    "date": str(date_text or ""),
                    "url": str(url),
                }
            )

    return summaries


def _summarize_eps_revisions(ticker: yf.Ticker) -> dict[str, Any]:
    revisions = _safe_dataframe(lambda: ticker.get_eps_revisions())
    if revisions is None or revisions.empty:
        return {"name": "EPS-Revisionen", "score": 0, "summary": "Keine EPS-Revisionen verfuegbar."}

    total_up = 0
    total_down = 0
    for column in revisions.columns:
        normalized = str(column).lower()
        numeric = pd.to_numeric(revisions[column], errors="coerce").fillna(0)
        if "up" in normalized:
            total_up += int(numeric.sum())
        elif "down" in normalized:
            total_down += int(numeric.sum())

    net_revisions = total_up - total_down
    score = 0
    if net_revisions > 0:
        score = min(15, 6 + net_revisions * 3)
    elif net_revisions < 0:
        score = max(-5, net_revisions)

    summary = f"EPS-Revisionen: {total_up} hoch, {total_down} runter"
    if net_revisions > 0:
        summary += " - positive Revisionstendenz"
    elif net_revisions < 0:
        summary += " - gemischte bis negative Tendenz"

    return {"name": "EPS-Revisionen", "score": score, "summary": summary, "up": total_up, "down": total_down}


def _summarize_price_targets(ticker: yf.Ticker, info: dict[str, Any], history: pd.DataFrame | None) -> dict[str, Any]:
    import finnhub_cache
    symbol = ticker.ticker
    fh_recoms = finnhub_cache.get_recommendations(symbol)

    current_price = _get_current_price(info, history)
    target_mean = target_high = target_low = None
    targets = _safe_get(lambda: ticker.get_analyst_price_targets(), {})
    if isinstance(targets, dict):
        target_mean = _safe_float(targets.get("mean"))
        target_high = _safe_float(targets.get("high"))
        target_low = _safe_float(targets.get("low"))

    if current_price is None or target_mean is None or current_price <= 0:
        return {"name": "Kursziele & Konsens", "score": 0, "summary": "Kursziel-Daten vorhanden, aber nicht sauber vergleichbar."}

    target_gap_percent = ((target_mean - current_price) / current_price) * 100
    score = 0
    if target_gap_percent >= 20:
        score += 10
    elif target_gap_percent >= 10:
        score += 5
    elif target_gap_percent > 0:
        score += 2

    analyst_count = 0
    buy_ratio = 0.0

    # Try Finnhub first for recommendations
    if fh_recoms and isinstance(fh_recoms, list) and len(fh_recoms) > 0:
        latest = fh_recoms[0]
        strong_buy = _safe_float(latest.get("strongBuy", 0)) or 0
        buy = _safe_float(latest.get("buy", 0)) or 0
        hold = _safe_float(latest.get("hold", 0)) or 0
        sell = _safe_float(latest.get("sell", 0)) or 0
        strong_sell = _safe_float(latest.get("strongSell", 0)) or 0

        analyst_count = strong_buy + buy + hold + sell + strong_sell
        if analyst_count > 0:
            buy_ratio = (strong_buy + buy) / analyst_count
    else:
        # Fallback to yfinance for recommendations
        recom_summary = _safe_dataframe(lambda: ticker.get_recommendations_summary())
        if recom_summary is not None and not recom_summary.empty:
            latest = recom_summary.iloc[0]
            strong_buy = _safe_float(latest.get("strongBuy", 0)) or 0
            buy = _safe_float(latest.get("buy", 0)) or 0
            hold = _safe_float(latest.get("hold", 0)) or 0
            sell = _safe_float(latest.get("sell", 0)) or 0
            strong_sell = _safe_float(latest.get("strongSell", 0)) or 0

            analyst_count = strong_buy + buy + hold + sell + strong_sell
            if analyst_count > 0:
                buy_ratio = (strong_buy + buy) / analyst_count

    if analyst_count >= 5:
        if buy_ratio >= 0.8:
            score += 5
        elif buy_ratio >= 0.6:
            score += 3

    range_text = ""
    if target_low is not None and target_high is not None:
        range_text = f" (Spanne {target_low:.2f} bis {target_high:.2f})"

    summary = f"Mittel {target_mean:.2f} vs. Kurs {current_price:.2f} = {target_gap_percent:.1f}% Potenzial{range_text}"
    if analyst_count > 0:
        summary += f" | Konsens: {buy_ratio*100:.0f}% Buys ({int(analyst_count)} Analysten)"

    return {"name": "Kursziele & Konsens", "score": score, "summary": summary}


def clean_price_history(history: pd.DataFrame | None) -> pd.DataFrame | None:
    """Drop rows without a closing price.

    Before the open Yahoo often appends today's row with volume but no close (seen for Xetra
    symbols in the early run). Taken as the latest price it produced "Kurs nan" and 0 points.
    """
    if history is None or history.empty or "Close" not in history.columns:
        return history
    close = pd.to_numeric(history["Close"], errors="coerce")
    return history[close.notna() & (close > 0)]


def _summarize_price_volume(history: pd.DataFrame | None) -> dict[str, Any]:
    history = clean_price_history(history)
    if history is None or history.empty or len(history) < 25:
        return {"name": "Preis/Volumen", "score": 0, "summary": snapshot_store.MISSING_PRICE_SUMMARY}

    frame = history.copy().sort_index()
    close_series = pd.to_numeric(frame.get("Close"), errors="coerce")
    volume_series = pd.to_numeric(frame.get("Volume"), errors="coerce")
    if close_series is None or volume_series is None:
        return {"name": "Preis/Volumen", "score": 0, "summary": "Preis/Volumen-Daten nicht lesbar."}

    latest_close = float(close_series.iloc[-1])
    latest_volume = float(volume_series.iloc[-1])
    ma20 = float(close_series.tail(20).mean())
    ma50 = float(close_series.tail(50).mean()) if len(close_series) >= 50 else ma20
    avg_volume_20 = float(volume_series.tail(20).mean())
    volume_ratio = latest_volume / avg_volume_20 if avg_volume_20 > 0 else 0
    return_5d = ((latest_close / float(close_series.iloc[-6])) - 1) * 100 if len(close_series) >= 6 else 0
    
    # Check if the latest day is an up day
    prev_close = float(close_series.iloc[-2]) if len(close_series) >= 2 else latest_close
    is_up_day = latest_close >= prev_close

    base_score = 0
    if latest_close > ma20:
        base_score += 5
    if latest_close > ma50:
        base_score += 6
    if return_5d >= 7:
        base_score += 4
    elif return_5d <= -7:
        base_score -= 3

    vol_score = 0
    if is_up_day and latest_volume > (avg_volume_20 * 1.5):
        vol_score = 3

    total_score = max(-10, min(10, base_score + vol_score))

    summary = (
        f"Kurs {latest_close:.2f}, 5T {return_5d:.1f}%, Volumen {volume_ratio:.1f}x vs. 20T, "
        f"ueber MA20/MA50: {'ja' if latest_close > ma20 else 'nein'}/{'ja' if latest_close > ma50 else 'nein'}"
    )
    return {"name": "Preis/Volumen", "score": total_score, "summary": summary}


def _summarize_news_intensity(ticker: yf.Ticker) -> dict[str, Any]:
    news_items = _safe_get(lambda: ticker.get_news(count=10), [])
    if not isinstance(news_items, list) or not news_items:
        return {"name": "News-Sentiment", "score": 0, "summary": "Keine aktuelle News-Dichte erkennbar."}

    cutoff = datetime.utcnow().date() - pd.Timedelta(days=DEFAULT_SIGNAL_NEWS_WINDOW_DAYS)
    recent_headlines: list[str] = []
    for item in news_items:
        published_at = item.get("providerPublishTime") or item.get("content", {}).get("pubDate")
        date_text = _format_date_value(published_at)
        if not date_text:
            continue
        parsed = _extract_first_date(date_text)
        if parsed and parsed.date() >= cutoff:
            title = item.get("title") or item.get("content", {}).get("title", "")
            if title:
                recent_headlines.append(title)

    recent_count = len(recent_headlines)

    # Density sub-score (0–7)
    density_score = 0
    if recent_count >= 6:
        density_score = 7
    elif recent_count >= 4:
        density_score = 5
    elif recent_count >= 2:
        density_score = 3

    # Sentiment sub-score via Gemini (-8 to +8)
    sentiment_result = _analyze_news_sentiment(recent_headlines)
    sentiment_score = sentiment_result["score"]
    sentiment_label = sentiment_result["label"]

    total_score = max(-10, min(15, density_score + sentiment_score))

    summary = f"{recent_count} News in {DEFAULT_SIGNAL_NEWS_WINDOW_DAYS}T"
    if sentiment_label:
        summary += f" | Sentiment: {sentiment_label} ({sentiment_score:+d})"

    return {"name": "News-Sentiment", "score": total_score, "summary": summary}


def _analyze_news_sentiment(headlines: list[str]) -> dict[str, Any]:
    """Use Gemini to classify a batch of headlines as bullish/neutral/bearish.
    Returns a score between -8 and +8 and a human-readable label.
    Falls back to keyword-based analysis if Gemini is unavailable."""
    if not headlines:
        return {"score": 0, "label": ""}

    # Try Gemini first
    if _GEMINI_AVAILABLE:
        try:
            return _analyze_sentiment_gemini(headlines)
        except Exception:
            pass

    # Fallback: keyword-based
    return _analyze_sentiment_keywords(headlines)


GEMINI_PRIMARY_MODEL = "gemini-3.5-flash-lite"
GEMINI_FALLBACK_MODEL = "gemini-flash-latest"


def _gemini_generate_text(api_key: str, prompt: str) -> str:
    """Call Gemini Flash on API v1 (gemini-3.5-flash-lite), falling back to v1beta alias if needed."""
    client = genai.Client(api_key=api_key)
    try:
        response = client.models.generate_content(model=GEMINI_PRIMARY_MODEL, contents=prompt)
    except Exception:
        beta_client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
        response = beta_client.models.generate_content(model=GEMINI_FALLBACK_MODEL, contents=prompt)
    return (response.text or "") if response else ""


def _analyze_sentiment_gemini(headlines: list[str]) -> dict[str, Any]:
    """Call Gemini Flash to analyze sentiment of news headlines."""
    from config_loader import get_secret

    api_key = get_secret("gemini", "api_key")
    if not api_key:
        raise RuntimeError("No Gemini API key configured")

    numbered = "\n".join(f"{i+1}. {h}" for i, h in enumerate(headlines[:10]))
    prompt = (
        "Analyze the sentiment of these stock news headlines. "
        "For each headline, respond with exactly one word: BULLISH, NEUTRAL, or BEARISH.\n"
        "Respond ONLY with the numbered results, one per line, like:\n"
        "1. BULLISH\n2. NEUTRAL\n"
        f"\nHeadlines:\n{numbered}"
    )

    text = _gemini_generate_text(api_key, prompt).upper()
    bullish = text.count("BULLISH")
    bearish = text.count("BEARISH")
    total = bullish + bearish + text.count("NEUTRAL")

    if total == 0:
        return {"score": 0, "label": "unklar"}

    net = bullish - bearish
    # Scale: each net bullish headline = +2, capped at ±8
    score = max(-8, min(8, net * 2))

    if net >= 2:
        label = f"positiv ({bullish}↑ {bearish}↓)"
    elif net <= -2:
        label = f"negativ ({bullish}↑ {bearish}↓)"
    else:
        label = f"neutral ({bullish}↑ {bearish}↓)"

    return {"score": score, "label": label}


def _analyze_sentiment_keywords(headlines: list[str]) -> dict[str, Any]:
    """Fallback keyword-based sentiment analysis when Gemini is not available."""
    BULLISH_KEYWORDS = (
        "beat", "beats", "upgrade", "upgraded", "raises", "raised", "outperform",
        "growth", "surge", "surges", "soars", "jumps", "rally", "record",
        "positive", "profit", "buy", "bullish", "strong", "higher",
    )
    BEARISH_KEYWORDS = (
        "miss", "misses", "downgrade", "downgraded", "cuts", "cut", "sell",
        "lawsuit", "investigation", "fraud", "crash", "plunge", "plunges",
        "decline", "loss", "losses", "warns", "warning", "bearish", "lower",
        "recall", "layoff", "layoffs", "bankruptcy",
    )

    bullish = 0
    bearish = 0
    for headline in headlines:
        lower = headline.lower()
        words = set(re.findall(r'\b\w+\b', lower))
        if words & set(BULLISH_KEYWORDS):
            bullish += 1
        if words & set(BEARISH_KEYWORDS):
            bearish += 1

    net = bullish - bearish
    score = max(-8, min(8, net * 2))

    if net >= 2:
        label = f"positiv ({bullish}↑ {bearish}↓)"
    elif net <= -2:
        label = f"negativ ({bullish}↑ {bearish}↓)"
    else:
        label = f"neutral ({bullish}↑ {bearish}↓)"

    return {"score": score, "label": label}


def _summarize_event_pressure(ticker: yf.Ticker, info: dict[str, Any]) -> dict[str, Any]:
    next_dates = _extract_next_dates(ticker, info, False)
    if not next_dates:
        return {"name": "Event-Druck", "score": 0, "summary": "Keine nahen Termine erkannt."}

    upcoming_days: list[int] = []
    next_earnings: str | None = None
    for entry in next_dates:
        parsed = _extract_first_date(entry)
        if parsed is None:
            continue
        delta_days = (parsed.date() - datetime.utcnow().date()).days
        if delta_days >= 0:
            upcoming_days.append(delta_days)
            if entry.lower().startswith("earnings"):
                day = parsed.date().isoformat()
                next_earnings = min(next_earnings, day) if next_earnings else day

    if not upcoming_days:
        return {"name": "Event-Druck", "score": 0, "summary": "Keine nahen Termine erkannt."}

    nearest = min(upcoming_days)
    score = 0
    if nearest <= 7:
        score = 5
    elif nearest <= 14:
        score = 3
    elif nearest <= 30:
        score = 1

    summary = f"Naechster Termin in {nearest} Tagen"
    return {"name": "Event-Druck", "score": score, "summary": summary, "next_earnings": next_earnings}


def insider_buy_value(transactions: pd.DataFrame | None, days: int = 90) -> float | None:
    """Value of open-market purchases of the last ``days`` days from Yahoo's insider table.

    Awards, gifts and sales do not count. None means the table could not be loaded.
    """
    import insider_sources

    return insider_sources.yahoo_buy_value(transactions, days=days)


def _summarize_insider_signal(ticker: yf.Ticker, is_etf: bool) -> dict[str, Any]:
    """Score insider buying activity. Nutzt Finnhub Insider Sentiment als primäre Quelle, 
    Fallback auf yfinance falls nicht verfügbar."""
    if is_etf:
        return {"name": "Insider-Aktivitaet", "score": 0, "summary": "Nicht relevant fuer ETFs."}

    import finnhub_cache
    symbol = ticker.ticker
    fh_insider = finnhub_cache.get_insider_sentiment(symbol)
    
    purchase_count = 0
    sell_count = 0
    provider = "YF"
    buy_value_usd = None

    # Try Finnhub First
    if fh_insider and isinstance(fh_insider, list) and len(fh_insider) > 0:
        provider = "Finnhub"
        # Sum up changes (positive = buying, negative = selling) from the recent sentiment data
        for item in fh_insider[-3:]: # Look at up to last 3 months
            change = _safe_float(item.get("change")) or 0
            if change > 0:
                purchase_count += change
            elif change < 0:
                sell_count += abs(change)
        
        # Scale down large counts for our scoring model
        if purchase_count > 100:
            purchase_count = 4
        elif purchase_count > 0:
            purchase_count = 2
            
        if sell_count > 100:
            sell_count = 4
        elif sell_count > 0:
            sell_count = 1
    else:
        # Fallback to yfinance
        transactions = _safe_dataframe(lambda: ticker.get_insider_transactions())
        buy_value_usd = insider_buy_value(transactions)
        if transactions is not None and not transactions.empty:
            columns = {str(col).lower(): col for col in transactions.columns}
            text_col = columns.get("text") or columns.get("transaction")
            if text_col:
                import insider_sources

                for _, row in transactions.head(20).iterrows():
                    text_val = str(row.get(text_col, "")).lower()
                    if insider_sources.is_open_market_buy(text_val):  # company buybacks are no insider buys
                        purchase_count += 1
                    elif any(kw in text_val for kw in ("sale", "sold", "sell", "verkauf", "disposition")):
                        sell_count += 1

    score = 0
    if purchase_count >= 4:
        score = 10
    elif purchase_count >= 2:
        score = 6
    elif purchase_count >= 1:
        score = 4

    if sell_count > purchase_count * 2:
        score = max(0, score - 3)

    if purchase_count == 0 and sell_count == 0:
        summary = "Keine Insider-Transaktionen erkannt."
    elif provider == "Finnhub":
        # Finnhub gives net share changes per month; the counts above are levels, not numbers of trades
        buys = {4: "Käufe über 100 Aktien", 2: "kleine Käufe"}.get(int(purchase_count), "keine Käufe")
        sells = {4: "Verkäufe über 100 Aktien", 1: "kleine Verkäufe"}.get(int(sell_count), "keine Verkäufe")
        summary = f"3 Monate netto: {buys}, {sells}"
    else:
        summary = f"{int(purchase_count)} Käufe, {int(sell_count)} Verkäufe"
        if purchase_count >= 4:
            summary += " - starkes Insider-Kaufsignal"
        elif purchase_count >= 2:
            summary += " - mehrfache Insiderkäufe"

    return {"name": "Insider-Aktivitaet", "score": score, "summary": summary, "buy_value_usd": buy_value_usd}


def _summarize_short_interest(info: dict[str, Any], history: pd.DataFrame | None = None) -> dict[str, Any]:
    """Score based on short interest with dual interpretation.
    High short + price above MA50 = squeeze potential (bullish).
    High short + price below MA50 = confirmed bearish pressure."""
    short_pct = _safe_float(info.get("shortPercentOfFloat"))
    short_ratio = _safe_float(info.get("shortRatio"))

    # Determine price vs MA50 for dual interpretation
    above_ma50 = True  # default: assume bullish if no history
    if history is not None and not history.empty and len(history) >= 50:
        close_series = pd.to_numeric(history.get("Close"), errors="coerce")
        if close_series is not None and not close_series.isna().all():
            latest_close = float(close_series.iloc[-1])
            ma50 = float(close_series.tail(50).mean())
            above_ma50 = latest_close > ma50



    if short_pct is None and short_ratio is None:
        return {"name": "Short Interest", "score": 0, "summary": "Keine Short-Interest-Daten verfuegbar."}

    score = 0
    parts = []

    if short_pct is not None:
        short_pct_display = short_pct * 100 if short_pct < 1 else short_pct
        parts.append(f"Short-Float: {short_pct_display:.1f}%")
        if above_ma50:
            if short_pct_display >= 20:
                score = 5
            elif short_pct_display >= 10:
                score = 3
            elif short_pct_display >= 5:
                score = 1
        else:
            # Bearish: confirmed selling pressure
            score = 0

    if short_ratio is not None:
        parts.append(f"Short-Ratio: {short_ratio:.1f} Tage")
        if above_ma50:
            if short_ratio >= 5 and score < 5:
                score = max(score, 4)
            elif short_ratio >= 3 and score < 3:
                score = max(score, 2)

    summary = ", ".join(parts) if parts else "Keine Short-Interest-Daten verfuegbar."
    if not above_ma50 and short_pct is not None:
        short_pct_display = short_pct * 100 if short_pct < 1 else short_pct
        if short_pct_display >= 10:
            summary += " - Kurs unter MA50, baerischer Druck"
        else:
            summary += " - moderate Leerverkaufsaktivitaet"
    elif score >= 4:
        summary += " - erhoehtes Squeeze-Potenzial (bullisch)."
    elif score > 0:
        summary += " - erhoehtes Squeeze-Potenzial (bullisch)."
    elif not above_ma50:
        score = 0
        summary += " - unter MA50 (baerisch)."

    return {"name": "Short Interest", "score": score, "summary": summary}


def _summarize_fundamentals(ticker: yf.Ticker, info: dict[str, Any]) -> dict[str, Any]:
    """Berechnet einen Score basierend auf P/E, PEG, Debt/Equity, FCF Yield und Gewinnmarge."""
    score = 0
    components = []
    forward_pe = _safe_float(info.get("forwardPE"))
    peg_ratio = _safe_float(info.get("pegRatio"))
    debt_equity = _safe_float(info.get("debtToEquity"))
    fcf = free_cashflow_in_market_currency(info)
    mcap = _safe_float(info.get("marketCap"))
    profit_margin = _safe_float(info.get("profitMargins"))

    if forward_pe is not None and forward_pe > 0:
        if forward_pe < 15:
            score += 2
            components.append(f"P/E {forward_pe:.1f}")
        elif forward_pe < 25:
            score += 1
            components.append(f"P/E {forward_pe:.1f}")
        elif forward_pe > 50:
            score -= 2
            components.append(f"P/E {forward_pe:.1f} (hoch)")

    if peg_ratio is not None and peg_ratio > 0:
        if peg_ratio < 1.0:
            score += 2
            components.append(f"PEG {peg_ratio:.2f}")
        elif peg_ratio < 1.5:
            score += 1
            components.append(f"PEG {peg_ratio:.2f}")

    if debt_equity is not None:
        if debt_equity < 50:
            score += 2
            components.append(f"D/E {debt_equity:.1f}")
        elif debt_equity < 100:
            score += 1

    if fcf is not None and mcap is not None and mcap > 0:
        fcf_yield = (fcf / mcap) * 100
        if fcf_yield > 5:
            score += 2
            components.append(f"FCF-Rendite {fcf_yield:.1f}%")
        elif fcf_yield > 2:
            score += 1

    if profit_margin is not None:
        if profit_margin > 0.20:
            score += 2
            components.append(f"Marge {profit_margin*100:.1f}%")
        elif profit_margin > 0.10:
            score += 1
            components.append(f"Marge {profit_margin*100:.1f}%")

    score = max(-2, min(10, score))
    summary = "Stark: " + ", ".join(components) if components else "Fundamentaldaten unauffällig."

    return {"name": "Fundamentale Bewertung", "score": score, "summary": summary}


# Regional benchmark mapping for relative strength comparison
REGIONAL_BENCHMARKS: dict[str, str] = {
    ".DE": "^GDAXI",    # DAX (Germany)
    ".F": "^GDAXI",     # Frankfurt
    ".MU": "^GDAXI",    # Munich
    ".DU": "^GDAXI",    # Duesseldorf
    ".VI": "^GDAXI",    # Vienna (close to DAX)
    ".SW": "^SSMI",     # Swiss SMI
    ".T": "^N225",      # Tokyo / Nikkei
    ".SA": "^BVSP",     # Bovespa (Brazil)
    ".TO": "^GSPTSE",   # TSX (Canada)
    ".NS": "^NSEI",     # Nifty 50 (India)
    ".BO": "^NSEI",     # Bombay
    ".L": "^FTSE",      # FTSE 100 (UK)
    ".PA": "^FCHI",     # CAC 40 (France)
    ".AS": "^AEX",      # AEX (Netherlands)
    ".MI": "^FTSEMIB.MI",  # FTSE MIB (Italy)
}


def _get_benchmark_symbol(stock_symbol: str) -> str:
    """Return the appropriate regional benchmark for a given stock symbol."""
    for suffix, benchmark in REGIONAL_BENCHMARKS.items():
        if stock_symbol.upper().endswith(suffix.upper()):
            return benchmark
    return "SPY"  # Default: S&P 500 for US and unknown


# ── Benchmark History Cache ──────────────────────────────────────────────────
# Only ~5 distinct benchmarks exist; cache them to avoid ~795 redundant calls.
_benchmark_cache_lock = threading.Lock()
_benchmark_cache: dict[str, pd.DataFrame | None] = {}


def _get_cached_benchmark_history(benchmark_symbol: str) -> pd.DataFrame | None:
    """Load benchmark history once per symbol and cache for all subsequent calls."""
    with _benchmark_cache_lock:
        if benchmark_symbol in _benchmark_cache:
            return _benchmark_cache[benchmark_symbol]
    result = clean_price_history(_safe_dataframe(
        lambda sym=benchmark_symbol: yf.Ticker(sym).history(period="1mo", auto_adjust=False)
    ))
    with _benchmark_cache_lock:
        _benchmark_cache[benchmark_symbol] = result
    return result


def _summarize_relative_strength(history: pd.DataFrame | None, symbol: str = "") -> dict[str, Any]:
    """Compare stock performance vs. regional benchmark over last month."""
    history = clean_price_history(history)
    if history is None or history.empty or len(history) < 20:
        return {"name": "Relative Staerke", "score": 0, "summary": "Nicht genug Kursdaten fuer Relative-Staerke-Berechnung."}

    close_series = pd.to_numeric(history.get("Close"), errors="coerce")
    if close_series is None or close_series.isna().all():
        return {"name": "Relative Staerke", "score": 0, "summary": "Kursdaten nicht lesbar."}

    stock_return_1m = ((float(close_series.iloc[-1]) / float(close_series.iloc[-20])) - 1) * 100

    benchmark_symbol = _get_benchmark_symbol(symbol)
    bench_history = _get_cached_benchmark_history(benchmark_symbol)
    if bench_history is not None and not bench_history.empty and len(bench_history) >= 10:
        bench_close = pd.to_numeric(bench_history.get("Close"), errors="coerce")
        if bench_close is not None and not bench_close.isna().all():
            benchmark_return = ((float(bench_close.iloc[-1]) / float(bench_close.iloc[0])) - 1) * 100
        else:
            benchmark_return = 0.0
    else:
        benchmark_return = 0.0

    relative_perf = stock_return_1m - benchmark_return

    score = 0
    if relative_perf >= 10:
        score = 5
    elif relative_perf >= 5:
        score = 3
    elif relative_perf >= 2:
        score = 1

    summary = f"1M-Perf: {stock_return_1m:.1f}% vs. {benchmark_symbol} {benchmark_return:.1f}% = {relative_perf:+.1f}% relativ"
    if relative_perf >= 10:
        summary += " - starke Outperformance"
    elif relative_perf >= 5:
        summary += " - solide Outperformance"

    return {"name": "Relative Staerke", "score": score, "summary": summary}


def _peer_basis(item: dict[str, Any]) -> tuple[str, tuple[str, str], float]:
    """Score and comparison group for the sector comparison.

    Stocks with a Rang-Score are compared by Rang-Score within their region and sector, because
    the Rang-Score itself is a ranking within the region. Stocks without one (ETFs, thin data)
    keep the comparison by Punkte-Score across the whole sector.
    """
    sector = str(item.get("sector") or "Unbekannt")
    score_v3 = item.get("brodel_score_v3")
    if isinstance(score_v3, (int, float)):
        return "rank", (symbol_region(item.get("symbol")), sector), float(score_v3)
    return "points", ("", sector), float(primary_score(item))


def add_watchlist_peer_context(signal_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, tuple[str, str]], list[tuple[dict[str, Any], float]]] = {}
    for item in signal_items:
        basis, group, score = _peer_basis(item)
        groups.setdefault((basis, group), []).append((item, score))

    enriched: list[dict[str, Any]] = []
    for item in signal_items:
        basis, group, score = _peer_basis(item)
        peers = groups.get((basis, group), [])
        sector_average = round(sum(peer_score for _, peer_score in peers) / len(peers), 1) if peers else 0
        rank = 1 + sum(1 for _, peer_score in peers if peer_score > score)

        top_peer = None
        others = sorted(
            ((peer, peer_score) for peer, peer_score in peers if peer.get("symbol") != item.get("symbol")),
            key=lambda pair: pair[1],
            reverse=True,
        )
        if others:
            best, best_score = others[0]
            top_peer = {
                "symbol": best.get("symbol"),
                "name": best.get("name"),
                "score": round(best_score, 1) if basis == "rank" else int(best_score),
            }

        peer_context = {
            "sector": group[1],
            "industry": item.get("industry") or "Unbekannt",
            "region": group[0] or None,
            "score_basis": basis,
            "sector_average": sector_average,
            "score_vs_sector": round(score - sector_average, 1),
            "sector_rank": rank,
            "sector_count": len(peers),
            "top_peer": top_peer,
        }

        enriched_item = dict(item)
        enriched_item["peer_context"] = peer_context
        enriched.append(enriched_item)

    return enriched


def _format_analyst_action(action: Any) -> str:
    normalized = str(action or "").strip().lower()
    action_map = {
        "up": "Hochstufung",
        "down": "Herabstufung",
        "main": "Bestaetigung",
        "init": "Neueinstufung",
        "reit": "Neueinstufung",
    }
    return action_map.get(normalized, "Aenderung")


def _get_row_value(row: Any, key: str) -> Any:
    for candidate in (key, key.lower(), key.upper(), key.capitalize()):
        if candidate in row:
            return row.get(candidate)
    return None


def _get_current_price(info: dict[str, Any], history: pd.DataFrame | None) -> float | None:
    for key in ("currentPrice", "regularMarketPrice", "previousClose"):
        value = _safe_float(info.get(key))
        if value is not None and value > 0:
            return value

    if history is not None and not history.empty and "Close" in history.columns:
        close_value = _safe_float(history["Close"].iloc[-1])
        if close_value is not None and close_value > 0:
            return close_value

    return None


def _safe_float(value: Any) -> float | None:
    try:
        converted = float(value)
    except (TypeError, ValueError):
        return None
    if pd.isna(converted):
        return None
    return converted


def _is_relevant_calendar_label(label: str) -> bool:
    normalized = label.strip().lower()
    relevant_terms = ("earnings", "dividend", "ex-dividend", "split", "event")
    return any(term in normalized for term in relevant_terms)


def _safe_get(loader: Any, fallback: Any) -> Any:
    try:
        value = loader()
        return fallback if value is None else value
    except Exception:
        return fallback


def _safe_dataframe(loader: Any) -> pd.DataFrame | None:
    value = _safe_get(loader, None)
    if isinstance(value, pd.DataFrame):
        return value
    return None


def _format_date_value(value: Any) -> str | None:
    if value is None or value == "":
        return None

    if hasattr(value, "iloc") and not isinstance(value, str):
        if len(value) > 0:
            return _format_date_value(value.iloc[0])
        return None

    if hasattr(value, "tolist") and not isinstance(value, str):
        try:
            value = value.tolist()
        except Exception:
            pass

    if isinstance(value, (list, tuple)) and value:
        return _format_date_value(value[0])

    if isinstance(value, pd.Timestamp):
        return value.tz_localize(None).strftime("%Y-%m-%d") if value.tzinfo else value.strftime("%Y-%m-%d")

    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")

    if isinstance(value, (int, float)):
        try:
            return datetime.utcfromtimestamp(value).strftime("%Y-%m-%d")
        except (OSError, OverflowError, ValueError):
            return str(value)

    parsed = pd.to_datetime(value, errors="coerce")
    
    # NEW: Ensure parsed is a scalar before calling pd.notna
    if hasattr(parsed, "__iter__") and not isinstance(parsed, str):
        if len(parsed) > 0:
            parsed = parsed[0]
        else:
            parsed = pd.NaT

    if pd.notna(parsed):
        parsed_ts = pd.Timestamp(parsed)
        return parsed_ts.strftime("%Y-%m-%d")

    text = str(value).strip()
    return text or None


def _clean_scalar(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


SECTOR_TRANSLATIONS: dict[str, str] = {
    "Technology": "Technologie",
    "Healthcare": "Gesundheitswesen & Pharma",
    "Financial Services": "Finanzdienstleistungen",
    "Consumer Cyclical": "Zyklischer Konsum",
    "Consumer Defensive": "Konsumgüter & Basiskonsum",
    "Industrials": "Industrie & Produktion",
    "Energy": "Energie & Rohstoffe",
    "Utilities": "Versorger & Infrastruktur",
    "Real Estate": "Immobilien",
    "Basic Materials": "Grundstoffe & Chemie",
    "Communication Services": "Kommunikation & Medien",
}


def generate_german_company_summary(symbol: str, info: dict[str, Any]) -> str:
    """Generate or retrieve a concise German company summary."""
    name = info.get("longName") or info.get("shortName") or symbol
    sector = info.get("sector", "")
    sector_de = SECTOR_TRANSLATIONS.get(sector, sector)
    industry = info.get("industry", "")
    raw_summary = info.get("longBusinessSummary") or ""

    if _GEMINI_AVAILABLE and raw_summary:
        try:
            from config_loader import get_secret
            api_key = get_secret("gemini", "api_key")
            if api_key:
                prompt = (
                    f"Fasse die folgende Unternehmensbeschreibung von {name} ({symbol}) "
                    f"in 2 bis 3 prägnanten, professionellen deutschen Sätzen zusammen. "
                    f"Erkläre kurz das Kerngeschäft, Hauptprodukte/Dienstleistungen und die Marktstellung. "
                    f"Antworte ausschließlich mit dem deutschen Fließtext:\n\n{raw_summary[:1500]}"
                )
                generated = _gemini_generate_text(api_key, prompt).strip()
                if generated:
                    return generated
        except Exception:
            pass

    details: list[str] = []
    if sector_de and industry:
        details.append(f"{name} ist ein Unternehmen im Bereich {industry} ({sector_de})")
    elif sector_de:
        details.append(f"{name} ist im Sektor {sector_de} tätig")
    else:
        details.append(f"{name} ist ein börsennotiertes Unternehmen")

    city = info.get("city")
    country = info.get("country")
    if city and country:
        details[0] += f" mit Hauptsitz in {city}, {country}."
    elif country:
        details[0] += f" mit Hauptsitz in {country}."
    else:
        details[0] += "."

    employees = info.get("fullTimeEmployees")
    if employees:
        details.append(f"Das Unternehmen beschäftigt ca. {employees:,} Mitarbeiter.")

    if raw_summary:
        snippet = raw_summary.strip().replace("\n", " ")
        if len(snippet) > 300:
            snippet = snippet[:300].rsplit(" ", 1)[0] + "..."
        details.append(f"Geschäftsbeschreibung (Auszug): {snippet}")

    return " ".join(details)


MINOR_UNIT_CURRENCIES = {"GBp": ("GBP", 100), "GBX": ("GBP", 100), "ILA": ("ILS", 100), "ZAc": ("ZAR", 100)}


def quote_currency_units(currency: str | None) -> tuple[str, int]:
    """Main currency and divisor for a quote currency: London quotes in pence (GBp), 100 pence = 1 GBP."""
    value = str(currency or "EUR")
    return MINOR_UNIT_CURRENCIES.get(value, (value, 1))


def dividend_yield_percent(dividend_yield: Any, trailing_yield: Any = None) -> float | None:
    """Dividend yield in percent.

    Yahoo switched ``dividendYield`` from a fraction (0.005) to percent (0.5). The trailing
    yield is still a fraction, so it decides which reading fits; without it the value is read as
    percent, the current format.
    """
    raw = _safe_float(dividend_yield)
    if raw is None:
        return None
    trailing = _safe_float(trailing_yield)
    if trailing and trailing > 0:
        as_percent, as_fraction = raw, raw * 100
        reference = trailing * 100
        return round(as_percent if abs(as_percent - reference) <= abs(as_fraction - reference) else as_fraction, 2)
    return round(raw, 2)


def _fx_close_series(from_currency: str, to_currency: str) -> pd.Series | None:
    """Daily closes of one unit of ``from_currency`` in ``to_currency`` (5 years), or None."""
    if from_currency == to_currency:
        return None
    hist = _safe_dataframe(lambda: yf.Ticker(f"{from_currency}{to_currency}=X").history(period="5y"))
    if hist is None or hist.empty or "Close" not in hist:
        return None
    series = hist["Close"].dropna()
    if series.index.tz is not None:
        series.index = series.index.tz_localize(None)
    return series if not series.empty else None


def _first_row_float(df: pd.DataFrame, keys: tuple[str, ...] | list[str], col: Any) -> float | None:
    """Return the first non-null numeric value among candidate row names for column ``col``."""
    for key in keys:
        if key in df.index:
            val = _safe_float(df.at[key, col])
            if val is not None:
                return val
    return None


def _extract_annual_eps_series(
    ticker: yf.Ticker,
    income_stmt: pd.DataFrame | None,
    info: dict[str, Any],
) -> pd.Series:
    """Annual EPS per quoted share.

    Yahoo removed ``Diluted EPS`` / ``Basic EPS`` from the free ``fundamentals-timeseries``
    income statement endpoint. When those rows are absent, compute EPS from annual Net Income
    attributable to common stockholders divided by balance-sheet ordinary shares (adjusted to
    quoted units for ADRs such as TSM 1:5 or multi-class ratios such as BRK-B 1500:1).
    """
    if income_stmt is None or income_stmt.empty:
        return pd.Series(dtype=float)

    for eps_key in ("Diluted EPS", "Basic EPS"):
        if eps_key in income_stmt.index:
            direct = pd.to_numeric(income_stmt.loc[eps_key], errors="coerce").dropna()
            if not direct.empty:
                return direct

    ni_keys = ("Diluted NI Availto Com Stockholders", "Net Income Common Stockholders", "Net Income")
    ni_vals: dict[Any, float] = {}
    for col in income_stmt.columns:
        val = _first_row_float(income_stmt, ni_keys, col)
        if val is not None:
            ni_vals[col] = val
    if not ni_vals:
        return pd.Series(dtype=float)

    balance_sheet = _safe_dataframe(lambda: ticker.balance_sheet)
    if balance_sheet is None or balance_sheet.empty:
        return pd.Series(dtype=float)

    sh_keys = ("Ordinary Shares Number", "Share Issued")
    sh_vals: dict[Any, float] = {}
    for col in balance_sheet.columns:
        val = _first_row_float(balance_sheet, sh_keys, col)
        if val is not None and val > 0:
            sh_vals[col] = val
    if not sh_vals:
        return pd.Series(dtype=float)

    sh_series = pd.Series(sh_vals, dtype=float)
    sh_sorted = sorted(sh_vals.items(), key=lambda pair: pd.to_datetime(pair[0]))
    latest_bs_shares = sh_sorted[-1][1]
    quoted_shares = _safe_float(info.get("impliedSharesOutstanding")) or _safe_float(info.get("sharesOutstanding"))
    if quoted_shares and quoted_shares > 0 and latest_bs_shares > 0:
        unit_ratio = latest_bs_shares / quoted_shares
        if unit_ratio < 0.5 or unit_ratio > 1.8:
            sh_series = sh_series * (quoted_shares / latest_bs_shares)

    sh_by_date: dict[Any, float] = {}
    for col, val in sh_series.items():
        try:
            dt_norm = pd.to_datetime(col)
            if dt_norm.tzinfo is not None:
                dt_norm = dt_norm.tz_localize(None)
            sh_by_date[dt_norm.date()] = float(val)
        except Exception:
            continue

    eps_data: dict[Any, float] = {}
    for col, ni_val in ni_vals.items():
        try:
            dt_norm = pd.to_datetime(col)
            if dt_norm.tzinfo is not None:
                dt_norm = dt_norm.tz_localize(None)
            shares = sh_by_date.get(dt_norm.date())
            if shares and shares > 0:
                eps_data[col] = ni_val / shares
        except Exception:
            continue
    return pd.Series(eps_data, dtype=float)


def has_extended_fundamentals_data(ext: dict[str, Any] | None) -> bool:
    """True when Yahoo returned real company figures rather than an empty/throttled payload."""
    if not isinstance(ext, dict):
        return False
    return any(
        ext.get(key) is not None and ext.get(key) != []
        for key in (
            "current_price",
            "market_cap",
            "trailing_pe",
            "forward_pe",
            "dividend_rate",
            "dividend_yield_pct",
            "gross_margin_ttm",
            "operating_margin_ttm",
            "gross_margin_history",
            "operating_cost_history",
            "pe_trend",
            "dividend_history",
        )
    )


_EXTENDED_FUNDAMENTALS_TTL = 3600
_EXTENDED_FUNDAMENTALS_MAXSIZE = 128
_extended_fundamentals_lock = threading.Lock()
_extended_fundamentals_cache: dict[str, tuple[float, dict[str, Any]]] = {}


def _clear_extended_fundamentals_memory_cache(symbol: str | None = None) -> None:
    with _extended_fundamentals_lock:
        if symbol is None:
            _extended_fundamentals_cache.clear()
        else:
            _extended_fundamentals_cache.pop(symbol, None)


def fetch_company_extended_fundamentals(symbol: str) -> dict[str, Any]:
    """Fetch extended fundamentals: German company profile, P/E metrics & trend, and dividend history/streak."""
    now_ts = time.monotonic()
    with _extended_fundamentals_lock:
        cached = _extended_fundamentals_cache.get(symbol)
        if cached is not None and (now_ts - cached[0]) < _EXTENDED_FUNDAMENTALS_TTL:
            return cached[1]

    result = _fetch_company_extended_fundamentals_uncached(symbol)
    if has_extended_fundamentals_data(result):
        with _extended_fundamentals_lock:
            if len(_extended_fundamentals_cache) >= _EXTENDED_FUNDAMENTALS_MAXSIZE and symbol not in _extended_fundamentals_cache:
                oldest_key = next(iter(_extended_fundamentals_cache))
                _extended_fundamentals_cache.pop(oldest_key, None)
            _extended_fundamentals_cache[symbol] = (now_ts, result)
    return result


fetch_company_extended_fundamentals.cache_clear = _clear_extended_fundamentals_memory_cache  # type: ignore[attr-defined]


def _fetch_company_extended_fundamentals_uncached(symbol: str) -> dict[str, Any]:
    ticker = yf.Ticker(symbol)
    info = _safe_get(lambda: ticker.get_info(), {}) or {}

    summary_de = generate_german_company_summary(symbol, info)
    currency = str(info.get("currency") or "EUR")  # quote currency: price, target, dividends per share
    main_currency, price_divisor = quote_currency_units(currency)
    financial_currency = str(info.get("financialCurrency") or main_currency)  # income statement, EPS
    sector = info.get("sector") or "Unbekannt"
    sector_de = SECTOR_TRANSLATIONS.get(sector, sector)
    industry = info.get("industry") or "Unbekannt"

    trailing_pe = _safe_float(info.get("trailingPE"))
    forward_pe = _safe_float(info.get("forwardPE"))
    peg_ratio = _safe_float(info.get("pegRatio"))

    pe_trend: list[dict[str, Any]] = []
    income_stmt = _safe_dataframe(lambda: ticker.income_stmt)
    eps_series = _extract_annual_eps_series(ticker, income_stmt, info)
    if not eps_series.empty:
        hist = clean_price_history(_safe_dataframe(lambda: ticker.history(period="5y", auto_adjust=False)))
        fx_series = _fx_close_series(main_currency, financial_currency)
        if hist is not None and not hist.empty:
            hist_clean = hist.copy()
            if hist_clean.index.tz is not None:
                hist_clean.index = hist_clean.index.tz_localize(None)
            for dt_col, eps_val in eps_series.items():
                try:
                    dt = pd.to_datetime(dt_col)
                    if dt.tzinfo is not None:
                        dt = dt.tz_localize(None)
                    eps_float = float(eps_val)
                    nearby = hist_clean[hist_clean.index <= dt]
                    close_val = _safe_float(nearby["Close"].iloc[-1]) if not nearby.empty else None
                    # Price per share in the currency of the EPS (pence to pounds, then FX if needed)
                    price_in_eps_currency = close_val / price_divisor if close_val else None
                    if price_in_eps_currency and main_currency != financial_currency:
                        fx_nearby = fx_series[fx_series.index <= dt] if fx_series is not None else None
                        rate = float(fx_nearby.iloc[-1]) if fx_nearby is not None and not fx_nearby.empty else None
                        price_in_eps_currency = price_in_eps_currency * rate if rate else None
                    pe_val = round(price_in_eps_currency / eps_float, 1) if (price_in_eps_currency and eps_float > 0) else None
                    pe_trend.append({
                        "Jahr": int(dt.year),
                        "EPS": round(eps_float, 2),
                        "Kurs": round(close_val, 2) if close_val else None,
                        "KGV": pe_val,
                    })
                except Exception:
                    continue
        pe_trend.sort(key=lambda x: x["Jahr"])

    divs = _safe_get(lambda: ticker.dividends, None)
    current_year = datetime.now(timezone.utc).year
    div_records: list[dict[str, Any]] = []
    streak_years = 0

    if divs is not None and not divs.empty:
        try:
            div_series = divs.iloc[:, 0] if isinstance(divs, pd.DataFrame) else divs
            annual_divs = div_series.groupby(div_series.index.year).sum()
            hist_max = clean_price_history(_safe_dataframe(lambda: ticker.history(period="max", auto_adjust=False)))
            if hist_max is not None and not hist_max.empty:
                hist_max_clean = hist_max.copy()
                if hist_max_clean.index.tz is not None:
                    hist_max_clean.index = hist_max_clean.index.tz_localize(None)
                all_years = [int(y) for y in annual_divs.index if int(y) <= current_year]
                for y in all_years[-15:]:
                    val = float(annual_divs.loc[y])
                    y_slice = hist_max_clean[hist_max_clean.index.year == y]
                    close_val = _safe_float(y_slice["Close"].iloc[-1]) if not y_slice.empty else None
                    if close_val is None and y == current_year:
                        close_val = _safe_float(info.get("currentPrice")) or _safe_float(info.get("regularMarketPrice"))
                    y_pct = round((val / close_val) * 100, 2) if (close_val and close_val > 0) else None
                    
                    prev_idx = all_years.index(y) - 1
                    prev_val = float(annual_divs.loc[all_years[prev_idx]]) if prev_idx >= 0 else None
                    chg_pct = round(((val - prev_val) / prev_val) * 100, 1) if (prev_val and prev_val > 0) else None
                    if y >= current_year:
                        chg_pct = None  # the running year is not complete, a growth rate would mislead
                    
                    div_records.append({
                        "Jahr": int(y),
                        "Dividende": round(val, 2),
                        "Rendite (%)": y_pct,
                        "Wachstum (%)": chg_pct,
                    })

                completed_years = [y for y in all_years if y < current_year]
            div_records.sort(key=lambda x: x["Jahr"])
        except Exception:
            pass

    div_yield_pct = dividend_yield_percent(info.get("dividendYield"), info.get("trailingAnnualDividendYield"))

    # Yahoo gives the rate in the main currency (GBP), the dividend history in the quote unit (pence)
    div_rate = _safe_float(info.get("dividendRate"))
    if div_rate is not None:
        div_rate = round(div_rate * price_divisor, 4)
    else:
        div_rate = _safe_float(info.get("trailingAnnualDividendRate"))
    if div_rate is None and div_records:
        div_rate = div_records[-1]["Dividende"]

    # Calculate dividend increase streak (resets to 0 if reduced in current year)
    streak_years = 0
    if divs is not None and not divs.empty:
        try:
            div_series = divs.iloc[:, 0] if isinstance(divs, pd.DataFrame) else divs
            annual_divs = div_series.groupby(div_series.index.year).sum()
            all_years = [int(y) for y in annual_divs.index if int(y) <= current_year]
            completed_years = [y for y in all_years if y < current_year]

            has_cut_in_current_year = False
            if completed_years and div_rate is not None:
                last_completed_year = completed_years[-1]
                prev_completed_val = float(annual_divs.loc[last_completed_year])
                if prev_completed_val > 0 and div_rate < prev_completed_val:
                    has_cut_in_current_year = True

            if not has_cut_in_current_year and completed_years:
                last_completed_year = completed_years[-1]
                prev_completed_val = float(annual_divs.loc[last_completed_year])
                if div_rate is not None and div_rate > prev_completed_val:
                    streak_years = 1
                else:
                    streak_years = 0

                for j in range(len(completed_years) - 1, 0, -1):
                    if annual_divs.loc[completed_years[j]] > annual_divs.loc[completed_years[j - 1]]:
                        streak_years += 1
                    else:
                        break
        except Exception:
            pass

    # Gross Profit, Gross Margin & Operating Expenses history
    gross_margin_history: list[dict[str, Any]] = []
    operating_cost_history: list[dict[str, Any]] = []
    if income_stmt is not None and not income_stmt.empty:
        rev_keys = ("Total Revenue", "Operating Revenue")
        gp_keys = ("Gross Profit",)
        opex_keys = ("Operating Expense", "Total Operating Expense", "Operating Expenses")
        rd_keys = ("Research And Development", "Research & Development", "Research and Development")
        sga_keys = (
            "Selling General And Administration",
            "Selling General Administrative",
            "Selling General and Administrative",
            "Selling, General and Administrative",
            "General And Administrative Expense",
        )
        op_inc_keys = ("Operating Income", "Operating Profit", "Total Operating Income As Reported", "EBIT", "Ebit", "Operating Profit / Loss")

        col_dates = []
        for c in income_stmt.columns:
            try:
                col_dates.append((pd.to_datetime(c), c))
            except Exception:
                continue
        col_dates.sort(key=lambda x: x[0])

        for dt, c in col_dates:
            year = int(dt.year)
            rev_val = _first_row_float(income_stmt, rev_keys, c)
            gp_val = _first_row_float(income_stmt, gp_keys, c)
            opex_val = _first_row_float(income_stmt, opex_keys, c)
            rd_val = _first_row_float(income_stmt, rd_keys, c)
            sga_val = _first_row_float(income_stmt, sga_keys, c)
            op_inc_val = _first_row_float(income_stmt, op_inc_keys, c)
            if op_inc_val is None and gp_val is not None and opex_val is not None:
                op_inc_val = round(gp_val - opex_val, 2)

            # Skip trailing stub columns from Yahoo that carry neither revenue, gross profit nor operating profit
            if rev_val is None and gp_val is None and op_inc_val is None:
                continue

            margin_pct = round((gp_val / rev_val) * 100, 2) if (gp_val is not None and rev_val and rev_val > 0) else None
            if gp_val is not None or rev_val is not None:
                gross_margin_history.append({
                    "Jahr": year,
                    "Umsatz": rev_val,
                    "Bruttogewinn": gp_val,
                    "Bruttomarge": margin_pct,
                })

            op_margin_pct = round((op_inc_val / rev_val) * 100, 2) if (op_inc_val is not None and rev_val and rev_val > 0) else None
            opex_ratio_pct = round((opex_val / rev_val) * 100, 2) if (opex_val is not None and rev_val and rev_val > 0) else None
            rd_ratio_pct = round((rd_val / rev_val) * 100, 2) if (rd_val is not None and rev_val and rev_val > 0) else None
            sga_ratio_pct = round((sga_val / rev_val) * 100, 2) if (sga_val is not None and rev_val and rev_val > 0) else None

            if opex_val is not None or rd_val is not None or sga_val is not None or op_inc_val is not None:
                operating_cost_history.append({
                    "Jahr": year,
                    "Umsatz": rev_val,
                    "OpEx": opex_val,
                    "FE": rd_val,
                    "SGA": sga_val,
                    "Operativer_Gewinn": op_inc_val,
                    "EBIT": op_inc_val,
                    "Operative_Marge": op_margin_pct,
                    "OpEx_Quote": opex_ratio_pct,
                    "FE_Quote": rd_ratio_pct,
                    "SGA_Quote": sga_ratio_pct,
                })

    raw_gm = _safe_float(info.get("grossMargins"))
    # Yahoo reports exactly 0 for banks and insurers, where these margins do not exist
    gross_margin_ttm = round(raw_gm * 100, 2) if raw_gm else None

    raw_om = _safe_float(info.get("operatingMargins"))
    operating_margin_ttm = round(raw_om * 100, 2) if raw_om else None

    # Future valuation & analyst consensus
    target_mean = _safe_float(info.get("targetMeanPrice"))
    target_median = _safe_float(info.get("targetMedianPrice"))
    target_high = _safe_float(info.get("targetHighPrice"))
    target_low = _safe_float(info.get("targetLowPrice"))
    current_price = _safe_float(info.get("currentPrice")) or _safe_float(info.get("regularMarketPrice"))
    if not current_price and pe_trend and pe_trend[-1].get("Kurs"):
        current_price = pe_trend[-1]["Kurs"]

    upside_pct = None
    if target_mean and current_price and current_price > 0:
        upside_pct = round(((target_mean - current_price) / current_price) * 100, 1)

    market_cap = _safe_float(info.get("marketCap"))
    implied_market_cap = None
    if market_cap and target_mean and current_price and current_price > 0:
        implied_market_cap = round(market_cap * (target_mean / current_price))

    forward_eps = _safe_float(info.get("forwardEps"))
    analyst_count = info.get("numberOfAnalystOpinions")

    return {
        "symbol": symbol,
        "name": info.get("longName") or info.get("shortName") or symbol,
        "summary_de": summary_de,
        "sector_de": sector_de,
        "industry_de": industry,
        "country": info.get("country", "-"),
        "city": info.get("city", "-"),
        "website": info.get("website", ""),
        "employees": info.get("fullTimeEmployees"),
        "market_cap": market_cap,
        "currency": currency,
        "main_currency": main_currency,
        "financial_currency": financial_currency,
        "trailing_pe": trailing_pe,
        "forward_pe": forward_pe,
        "peg_ratio": peg_ratio,
        "pe_trend": pe_trend,
        "dividend_yield_pct": div_yield_pct,
        "dividend_rate": div_rate,
        "payout_ratio": _safe_float(info.get("payoutRatio")),
        "dividend_streak_years": streak_years,
        "dividend_history": div_records,
        "gross_margin_ttm": gross_margin_ttm,
        "gross_margin_history": gross_margin_history,
        "operating_margin_ttm": operating_margin_ttm,
        "operating_cost_history": operating_cost_history,
        "current_price": current_price,
        "target_mean_price": target_mean,
        "target_median_price": target_median,
        "target_high_price": target_high,
        "target_low_price": target_low,
        "upside_pct": upside_pct,
        "implied_market_cap": implied_market_cap,
        "forward_eps": forward_eps,
        "analyst_count": analyst_count,
    }