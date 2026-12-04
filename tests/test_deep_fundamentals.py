import pandas as pd
import pytest
from unittest.mock import MagicMock, patch
from stock_agent import fetch_company_extended_fundamentals


def test_fetch_company_extended_fundamentals_gross_margin_and_valuation():
    mock_ticker = MagicMock()
    mock_ticker.get_info.return_value = {
        "longName": "Test Tech Corp",
        "sector": "Technology",
        "industry": "Software",
        "country": "Germany",
        "city": "Walldorf",
        "fullTimeEmployees": 100000,
        "marketCap": 200_000_000_000,
        "currency": "EUR",
        "trailingPE": 30.5,
        "forwardPE": 25.0,
        "pegRatio": 1.8,
        "grossMargins": 0.725,
        "operatingMargins": 0.284,
        "currentPrice": 200.0,
        "targetMeanPrice": 240.0,
        "targetMedianPrice": 235.0,
        "targetHighPrice": 280.0,
        "targetLowPrice": 190.0,
        "forwardEps": 8.0,
        "numberOfAnalystOpinions": 25,
        "dividendYield": 0.015,
        "dividendRate": 3.0,
        "payoutRatio": 0.4,
    }

    income_df = pd.DataFrame(
        {
            "2022-12-31": [100_000_000_000, 70_000_000_000, 40_000_000_000, 15_000_000_000, 25_000_000_000, 30_000_000_000, 5.0],
            "2023-12-31": [110_000_000_000, 78_000_000_000, 44_000_000_000, 17_000_000_000, 27_000_000_000, 34_000_000_000, 5.5],
            "2024-12-31": [120_000_000_000, 87_000_000_000, 48_000_000_000, 19_000_000_000, 29_000_000_000, 39_000_000_000, 6.2],
        },
        index=[
            "Total Revenue",
            "Gross Profit",
            "Operating Expense",
            "Research And Development",
            "Selling General And Administration",
            "Operating Income",
            "Diluted EPS",
        ],
    )
    mock_ticker.income_stmt = income_df
    mock_ticker.history.return_value = pd.DataFrame(
        {"Close": [150.0, 180.0, 200.0]},
        index=pd.to_datetime(["2022-12-31", "2023-12-31", "2024-12-31"]),
    )
    mock_ticker.dividends = pd.Series(
        [2.0, 2.5, 3.0],
        index=pd.to_datetime(["2022-05-15", "2023-05-15", "2024-05-15"]),
    )

    with patch("yfinance.Ticker", return_value=mock_ticker):
        result = fetch_company_extended_fundamentals("TEST.DE")

    assert result["symbol"] == "TEST.DE"
    assert result["name"] == "Test Tech Corp"
    assert result["gross_margin_ttm"] == 72.5
    assert len(result["gross_margin_history"]) == 3

    h0 = result["gross_margin_history"][0]
    assert h0["Jahr"] == 2022
    assert h0["Umsatz"] == 100_000_000_000
    assert h0["Bruttogewinn"] == 70_000_000_000
    assert h0["Bruttomarge"] == 70.0

    h2 = result["gross_margin_history"][2]
    assert h2["Jahr"] == 2024
    assert h2["Umsatz"] == 120_000_000_000
    assert h2["Bruttogewinn"] == 87_000_000_000
    assert h2["Bruttomarge"] == 72.5

    # Operating Cost assertions
    assert result["operating_margin_ttm"] == 28.4
    assert len(result["operating_cost_history"]) == 3
    oh2 = result["operating_cost_history"][2]
    assert oh2["Jahr"] == 2024
    assert oh2["OpEx"] == 48_000_000_000
    assert oh2["FE"] == 19_000_000_000
    assert oh2["SGA"] == 29_000_000_000
    assert oh2["Operativer_Gewinn"] == 39_000_000_000
    assert oh2["Operative_Marge"] == 32.5
    assert oh2["OpEx_Quote"] == 40.0
    assert oh2["FE_Quote"] == 15.83
    assert oh2["SGA_Quote"] == 24.17
    assert oh2["EBIT"] == 39_000_000_000

    assert result["current_price"] == 200.0
    assert result["target_mean_price"] == 240.0
    assert result["target_median_price"] == 235.0
    # Upside: (240 - 200) / 200 = +20.0%
    assert result["upside_pct"] == 20.0
    # Implied market cap: 200 Mrd * (240 / 200) = 240 Mrd
    assert result["implied_market_cap"] == 240_000_000_000
    assert result["forward_pe"] == 25.0
    assert result["analyst_count"] == 25


def test_fetch_company_extended_fundamentals_no_gross_profit_bank_or_etf():
    mock_ticker = MagicMock()
    mock_ticker.get_info.return_value = {
        "longName": "Global Bank AG",
        "sector": "Financial Services",
        "grossMargins": None,
        "operatingMargins": None,
        "currentPrice": 50.0,
        "marketCap": 50_000_000_000,
    }
    income_df = pd.DataFrame(
        {
            "2023-12-31": [30_000_000_000, 2.0],
            "2024-12-31": [35_000_000_000, 2.5],
        },
        index=["Total Revenue", "Diluted EPS"],
    )
    mock_ticker.income_stmt = income_df
    mock_ticker.history.return_value = pd.DataFrame()
    mock_ticker.dividends = pd.Series(dtype=float)

    with patch("yfinance.Ticker", return_value=mock_ticker):
        result = fetch_company_extended_fundamentals("BANK.DE")

    assert result["symbol"] == "BANK.DE"
    assert result["gross_margin_ttm"] is None
    assert result["operating_margin_ttm"] is None
    # No Gross Profit index row, so gross profit and margin are None
    assert len(result["gross_margin_history"]) == 2
    assert result["gross_margin_history"][0]["Bruttogewinn"] is None
    assert result["gross_margin_history"][0]["Bruttomarge"] is None
    # No OpEx index rows, so operating_cost_history is empty
    assert result["operating_cost_history"] == []
    assert result["target_mean_price"] is None
    assert result["upside_pct"] is None
    assert result["implied_market_cap"] is None


def test_fetch_company_extended_fundamentals_opex_partial_sga_only():
    mock_ticker = MagicMock()
    mock_ticker.get_info.return_value = {
        "longName": "Consumer Retail SE",
        "sector": "Consumer Defensive",
        "grossMargins": 0.35,
        "operatingMargins": 0.08,
    }
    income_df = pd.DataFrame(
        {
            "2024-12-31": [50_000_000_000, 17_500_000_000, 13_500_000_000, 13_500_000_000, 4_000_000_000],
        },
        index=[
            "Operating Revenue",
            "Gross Profit",
            "Operating Expense",
            "Selling General and Administrative",
            "Operating Income",
        ],
    )
    mock_ticker.income_stmt = income_df
    mock_ticker.history.return_value = pd.DataFrame()
    mock_ticker.dividends = pd.Series(dtype=float)

    with patch("yfinance.Ticker", return_value=mock_ticker):
        result = fetch_company_extended_fundamentals("RETAIL.DE")

    assert result["operating_margin_ttm"] == 8.0
    assert len(result["operating_cost_history"]) == 1
    oh = result["operating_cost_history"][0]
    assert oh["Jahr"] == 2024
    assert oh["OpEx"] == 13_500_000_000
    assert oh["FE"] is None
    assert oh["FE_Quote"] is None
    assert oh["SGA"] == 13_500_000_000
    assert oh["SGA_Quote"] == 27.0
    assert oh["Operativer_Gewinn"] == 4_000_000_000
    assert oh["EBIT"] == 4_000_000_000
    assert oh["Operative_Marge"] == 8.0


def test_fetch_company_extended_fundamentals_ebit_calculated_fallback():
    """Verify that EBIT is calculated as Gross Profit - OpEx when Operating Income row is missing."""
    mock_ticker = MagicMock()
    mock_ticker.get_info.return_value = {
        "longName": "Fallback Industrial SE",
        "operatingMargins": 0.20,
    }
    income_df = pd.DataFrame(
        {
            "2024-12-31": [40_000_000_000, 20_000_000_000, 12_000_000_000],
        },
        index=[
            "Total Revenue",
            "Gross Profit",
            "Operating Expense",
            # Operating Income is intentionally missing
        ],
    )
    mock_ticker.income_stmt = income_df
    mock_ticker.history.return_value = pd.DataFrame()
    mock_ticker.dividends = pd.Series(dtype=float)

    with patch("yfinance.Ticker", return_value=mock_ticker):
        result = fetch_company_extended_fundamentals("IND.DE")

    assert len(result["operating_cost_history"]) == 1
    oh = result["operating_cost_history"][0]
    assert oh["Jahr"] == 2024
    assert oh["OpEx"] == 12_000_000_000
    # EBIT = Gross Profit (20 Mrd) - OpEx (12 Mrd) = 8 Mrd
    assert oh["EBIT"] == 8_000_000_000
    assert oh["Operativer_Gewinn"] == 8_000_000_000
    # Operative Marge = 8 / 40 = 20.0%
    assert oh["Operative_Marge"] == 20.0


def test_fetch_company_extended_fundamentals_dividend_streak_reset_on_cut():
    """Verify that dividend streak is 0 if the dividend rate in the current year is lower than previous year."""
    mock_ticker = MagicMock()
    mock_ticker.get_info.return_value = {
        "longName": "Dividend Cut Corp",
        "dividendRate": 1.50,  # Current rate cut down from 2.00
        "dividendYield": 0.03,
    }
    mock_ticker.income_stmt = pd.DataFrame()
    mock_ticker.history.return_value = pd.DataFrame()
    
    # 4 years of increases: 2021: 1.00, 2022: 1.20, 2023: 1.50, 2024: 2.00
    div_idx = pd.to_datetime(["2021-06-01", "2022-06-01", "2023-06-01", "2024-06-01"])
    mock_ticker.dividends = pd.Series([1.00, 1.20, 1.50, 2.00], index=div_idx)

    with patch("yfinance.Ticker", return_value=mock_ticker):
        result = fetch_company_extended_fundamentals("CUT.DE")

    # Because current dividendRate (1.50) < 2024 dividend (2.00), streak must be 0!
    assert result["dividend_streak_years"] == 0
    assert result["dividend_rate"] == 1.50





def test_dividend_yield_reads_both_yahoo_formats():
    from stock_agent import dividend_yield_percent

    assert dividend_yield_percent(0.32, 0.0031) == 0.32  # Apple, current format (percent)
    assert dividend_yield_percent(0.0032, 0.0031) == 0.32  # older format (fraction)
    assert dividend_yield_percent(2.86) == 2.86  # without trailing yield: current format
    assert dividend_yield_percent(None, 0.01) is None


def test_quote_currency_units_for_pence():
    from stock_agent import quote_currency_units

    assert quote_currency_units("GBp") == ("GBP", 100)
    assert quote_currency_units("USD") == ("USD", 1)
    assert quote_currency_units(None) == ("EUR", 1)


def test_london_stock_uses_pence_for_dividend_and_pounds_for_pe():
    """Yahoo: price and dividend history in pence, dividend rate in pounds, EPS in the report currency."""
    mock_ticker = MagicMock()
    mock_ticker.get_info.return_value = {
        "longName": "London Corp", "currency": "GBp", "financialCurrency": "GBP",
        "dividendRate": 1.50, "dividendYield": 3.0, "trailingAnnualDividendYield": 0.03, "currentPrice": 5000.0,
    }
    eps = pd.Series([4.0], index=[pd.Timestamp("2025-12-31")])
    mock_ticker.income_stmt = pd.DataFrame([eps], index=["Diluted EPS"])
    prices = pd.DataFrame({"Close": [5000.0]}, index=[pd.Timestamp("2025-12-30")])
    mock_ticker.history.return_value = prices
    mock_ticker.dividends = pd.Series([70.0, 75.0], index=[pd.Timestamp("2024-06-01"), pd.Timestamp("2025-06-01")])
    with patch("stock_agent.yf.Ticker", return_value=mock_ticker):
        fetch_company_extended_fundamentals.cache_clear()
        try:
            result = fetch_company_extended_fundamentals("LON.L")
        finally:
            fetch_company_extended_fundamentals.cache_clear()
    assert result["dividend_rate"] == 150.0  # pence, like the price and the history
    assert result["dividend_yield_pct"] == 3.0
    assert result["pe_trend"][0]["KGV"] == 12.5  # 50 pounds / 4 pounds EPS, not 5000 / 4
    assert result["main_currency"] == "GBP" and result["financial_currency"] == "GBP"
    assert result["dividend_streak_years"] == 2  # 150 pence beats 75, 75 beats 70: no false cut from mixing units


def test_pe_trend_computed_from_net_income_and_balance_sheet_when_eps_missing():
    """Yahoo removed Diluted EPS from income_stmt; P/E history falls back to Net Income / Ordinary Shares."""
    mock_ticker = MagicMock()
    mock_ticker.get_info.return_value = {
        "longName": "Apple Inc.",
        "currency": "USD",
        "financialCurrency": "USD",
        "impliedSharesOutstanding": 15_000_000_000,
        "currentPrice": 250.0,
    }
    mock_ticker.income_stmt = pd.DataFrame(
        {
            pd.Timestamp("2024-09-30"): [390_000_000_000.0, 90_000_000_000.0],
            pd.Timestamp("2025-09-30"): [420_000_000_000.0, 120_000_000_000.0],
        },
        index=["Total Revenue", "Diluted NI Availto Com Stockholders"],
    )
    mock_ticker.balance_sheet = pd.DataFrame(
        {
            pd.Timestamp("2024-09-30"): [15_000_000_000.0],
            pd.Timestamp("2025-09-30"): [15_000_000_000.0],
        },
        index=["Ordinary Shares Number"],
    )
    mock_ticker.history.return_value = pd.DataFrame(
        {"Close": [180.0, 240.0]},
        index=[pd.Timestamp("2024-09-30"), pd.Timestamp("2025-09-30")],
    )
    mock_ticker.dividends = pd.Series(dtype=float)

    with patch("stock_agent.yf.Ticker", return_value=mock_ticker):
        fetch_company_extended_fundamentals.cache_clear()
        try:
            result = fetch_company_extended_fundamentals("AAPL_NO_EPS")
        finally:
            fetch_company_extended_fundamentals.cache_clear()

    assert len(result["pe_trend"]) == 2
    # 2024: NI 90B / 15B shares = 6.0 EPS -> 180 / 6.0 = 30.0
    assert result["pe_trend"][0] == {"Jahr": 2024, "EPS": 6.0, "Kurs": 180.0, "KGV": 30.0}
    # 2025: NI 120B / 15B shares = 8.0 EPS -> 240 / 8.0 = 30.0
    assert result["pe_trend"][1] == {"Jahr": 2025, "EPS": 8.0, "Kurs": 240.0, "KGV": 30.0}


def test_pe_trend_normalizes_adr_share_ratio():
    """For ADRs like TSM (1 ADR = 5 ordinary shares), balance-sheet shares are converted to ADR units."""
    mock_ticker = MagicMock()
    mock_ticker.get_info.return_value = {
        "longName": "TSMC ADR",
        "currency": "USD",
        "financialCurrency": "USD",
        "impliedSharesOutstanding": 5_000_000_000,  # 5B ADRs vs 25B ordinary shares
        "currentPrice": 200.0,
    }
    mock_ticker.income_stmt = pd.DataFrame(
        {pd.Timestamp("2025-12-31"): [50_000_000_000.0]},
        index=["Net Income Common Stockholders"],
    )
    mock_ticker.balance_sheet = pd.DataFrame(
        {pd.Timestamp("2025-12-31"): [25_000_000_000.0]},
        index=["Ordinary Shares Number"],
    )
    mock_ticker.history.return_value = pd.DataFrame(
        {"Close": [200.0]},
        index=[pd.Timestamp("2025-12-31")],
    )
    mock_ticker.dividends = pd.Series(dtype=float)

    with patch("stock_agent.yf.Ticker", return_value=mock_ticker):
        fetch_company_extended_fundamentals.cache_clear()
        try:
            result = fetch_company_extended_fundamentals("TSM_ADR")
        finally:
            fetch_company_extended_fundamentals.cache_clear()

    # 50B NI / 5B ADR units = 10.0 EPS per ADR -> 200 / 10 = 20.0 P/E (not 100.0)
    assert result["pe_trend"] == [{"Jahr": 2025, "EPS": 10.0, "Kurs": 200.0, "KGV": 20.0}]


def test_income_history_skips_stub_year_without_revenue_or_operating_profit():
    """Yahoo often appends a 5th oldest year with NaN revenue/EBIT and only a single stray expense line."""
    mock_ticker = MagicMock()
    mock_ticker.get_info.return_value = {"longName": "Tokyo Electron", "currency": "JPY"}
    mock_ticker.income_stmt = pd.DataFrame(
        {
            pd.Timestamp("2022-03-31"): [float("nan"), float("nan"), float("nan"), 150_000_000_000.0],
            pd.Timestamp("2023-03-31"): [2_200_000_000_000.0, 980_000_000_000.0, 610_000_000_000.0, 140_000_000_000.0],
        },
        index=["Total Revenue", "Gross Profit", "Operating Income", "Selling General And Administration"],
    )
    mock_ticker.balance_sheet = pd.DataFrame()
    mock_ticker.history.return_value = pd.DataFrame()
    mock_ticker.dividends = pd.Series(dtype=float)

    with patch("stock_agent.yf.Ticker", return_value=mock_ticker):
        fetch_company_extended_fundamentals.cache_clear()
        try:
            result = fetch_company_extended_fundamentals("8035.T")
        finally:
            fetch_company_extended_fundamentals.cache_clear()

    assert [row["Jahr"] for row in result["gross_margin_history"]] == [2023]
    assert [row["Jahr"] for row in result["operating_cost_history"]] == [2023]


def test_dividend_history_ignores_trailing_nan_close_bar():
    """Before market open Yahoo appends a row with Close=NaN; dividend yield must use the last valid close."""
    current_year = pd.Timestamp.utcnow().year
    mock_ticker = MagicMock()
    mock_ticker.get_info.return_value = {"longName": "Toyota Motor", "currency": "JPY", "dividendRate": 100.0}
    mock_ticker.income_stmt = pd.DataFrame()
    mock_ticker.balance_sheet = pd.DataFrame()
    mock_ticker.history.return_value = pd.DataFrame(
        {"Close": [2500.0, 3200.0, float("nan")]},
        index=pd.to_datetime([f"{current_year - 1}-12-30", f"{current_year}-06-01", f"{current_year}-06-02"]),
    )
    mock_ticker.dividends = pd.Series(
        [90.0, 100.0],
        index=pd.to_datetime([f"{current_year - 1}-09-30", f"{current_year}-03-31"]),
    )

    with patch("stock_agent.yf.Ticker", return_value=mock_ticker):
        fetch_company_extended_fundamentals.cache_clear()
        try:
            result = fetch_company_extended_fundamentals("7203.T")
        finally:
            fetch_company_extended_fundamentals.cache_clear()

    by_year = {row["Jahr"]: row for row in result["dividend_history"]}
    assert by_year[current_year]["Rendite (%)"] == round(100.0 / 3200.0 * 100, 2)


def test_empty_throttled_fundamentals_are_not_cached_and_refresh_clears_both_caches():
    """Throttled empty responses must not stick in memory or Streamlit cache, and .clear() clears both."""
    import app

    calls = {"count": 0}

    def side_effect():
        calls["count"] += 1
        if calls["count"] == 1:
            return {}  # first call throttled by Yahoo
        return {"longName": "Recovered Corp", "currentPrice": 120.0, "marketCap": 10_000_000_000}

    mock_ticker = MagicMock()
    mock_ticker.get_info.side_effect = side_effect
    mock_ticker.income_stmt = pd.DataFrame()
    mock_ticker.balance_sheet = pd.DataFrame()
    mock_ticker.history.return_value = pd.DataFrame()
    mock_ticker.dividends = pd.Series(dtype=float)

    with patch("stock_agent.yf.Ticker", return_value=mock_ticker):
        app.get_extended_fundamentals.clear("THROT")
        try:
            first = app.get_extended_fundamentals("THROT")
            assert first["current_price"] is None
            second = app.get_extended_fundamentals("THROT")
            assert second["current_price"] == 120.0
            assert calls["count"] == 2

            # Third call hits cache; after .clear("THROT") it fetches fresh again
            _ = app.get_extended_fundamentals("THROT")
            assert calls["count"] == 2
            app.get_extended_fundamentals.clear("THROT")
            _ = app.get_extended_fundamentals("THROT")
            assert calls["count"] == 3
        finally:
            app.get_extended_fundamentals.clear("THROT")
