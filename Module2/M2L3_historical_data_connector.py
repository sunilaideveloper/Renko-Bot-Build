# M2L3_historical_data_connector.py

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Optional

import pandas as pd

# Module 1 import:
# We use the established Renko engine here to prove the handoff works.
from M1L1L2L3_renko_engine import RenkoConfig, build_renko_engine

# Module 2 Lesson 2 imports:
# These are the schema-layer tools that standardise raw provider data
# into the internal bot-ready format.
from M2L2_standard_data_schema import (
    normalise_standard_bars,
    prepare_renko_input,
    print_schema_report,
)

# =========================================================
# TYPE DEFINITIONS
# =========================================================

# The providers this lesson supports.
ProviderName = Literal["yahoo", "alpaca", "databento"]


# =========================================================
# REQUEST MODEL
# =========================================================

@dataclass
class HistoricalDataRequest:
    """
    A clean lesson-level request object for historical market data.

    Why this exists:
    - It keeps provider selection, symbol, timeframe, and date range
      in one clear place.
    - It avoids messy hard-coded requests scattered throughout the file.
    - It gives students a visible input contract for the connector layer.
    """
    provider: ProviderName
    symbol: str
    timeframe: str
    start: str | datetime | pd.Timestamp
    end: str | datetime | pd.Timestamp
    include_extended_hours: bool = False

    # Databento-specific settings
    databento_dataset: Optional[str] = None
    databento_schema: str = "ohlcv-1m"
    databento_stype_in: str = "raw_symbol"

    # Internal output timezone after standardisation
    output_timezone: str = "UTC"


# =========================================================
# GENERAL UTILITY FUNCTIONS
# =========================================================

def print_section_title(title: str) -> None:
    """
    Print a visible section divider so lesson output is easier to read.
    """
    print("=" * 100)
    print(title)
    print("=" * 100)


def coerce_timestamp(value: str | datetime | pd.Timestamp) -> pd.Timestamp:
    """
    Convert incoming date/time values into timezone-aware UTC pandas Timestamps.

    Why this matters:
    - Different providers can tolerate different input types.
    - Internally, we want one clean time standard before making requests.
    """
    ts = pd.Timestamp(value)

    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    else:
        ts = ts.tz_convert("UTC")

    return ts


# =========================================================
# PROVIDER-SPECIFIC TIMEFRAME MAPPING
# =========================================================

def map_yahoo_interval(timeframe: str) -> str:
    """
    Convert the lesson timeframe into a Yahoo-compatible interval string.

    Yahoo expects strings like:
    - 1m
    - 5m
    - 1d
    etc.
    """
    mapping = {
        "1m": "1m",
        "2m": "2m",
        "5m": "5m",
        "15m": "15m",
        "30m": "30m",
        "60m": "60m",
        "90m": "90m",
        "1h": "60m",
        "1d": "1d",
    }

    if timeframe not in mapping:
        raise ValueError(
            f"Unsupported Yahoo timeframe '{timeframe}'. "
            f"Use one of: {list(mapping.keys())}"
        )

    return mapping[timeframe]


def map_alpaca_timeframe(timeframe: str):
    """
    Convert the lesson timeframe into an Alpaca TimeFrame object.
    """
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit

    mapping = {
        "1m": TimeFrame(1, TimeFrameUnit.Minute),
        "5m": TimeFrame(5, TimeFrameUnit.Minute),
        "15m": TimeFrame(15, TimeFrameUnit.Minute),
        "30m": TimeFrame(30, TimeFrameUnit.Minute),
        "1h": TimeFrame(1, TimeFrameUnit.Hour),
        "1d": TimeFrame(1, TimeFrameUnit.Day),
    }

    if timeframe not in mapping:
        raise ValueError(
            f"Unsupported Alpaca timeframe '{timeframe}'. "
            f"Use one of: {list(mapping.keys())}"
        )

    return mapping[timeframe]


# =========================================================
# RAW PROVIDER FETCH FUNCTIONS
# =========================================================

def fetch_yahoo_raw_bars(request: HistoricalDataRequest) -> pd.DataFrame:
    """
    Fetch raw historical bars from Yahoo Finance via yfinance.

    Important lesson point:
    - Yahoo is a useful free teaching / research source.
    - It is not the same thing as a broker-grade or exchange-grade feed.
    - We still route it through the exact same internal schema layer.

    Important implementation point:
    - We pass datetime objects into yfinance, not custom-formatted strings.
    - For intraday Yahoo data, we enforce a recent rolling window because
      old intraday requests often fail.
    """
    import yfinance as yf

    interval = map_yahoo_interval(request.timeframe)
    start_ts = coerce_timestamp(request.start)
    end_ts = coerce_timestamp(request.end)

    # Yahoo intraday requests are best treated as recent-window requests.
    # If students try to ask for very old intraday data, we stop early
    # with a clear message instead of letting them stare at a cryptic failure.
    intraday_intervals = {"1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h"}
    now_utc = pd.Timestamp.now(tz="UTC")

    if interval in intraday_intervals:
        if (now_utc - start_ts) > pd.Timedelta(days=60):
            raise ValueError(
                "Yahoo intraday request is too old for this demo. "
                "Use a more recent date range for Yahoo intraday bars, "
                "or switch Yahoo to a daily timeframe."
            )

    raw = yf.download(
        tickers=request.symbol,
        start=start_ts.to_pydatetime(),
        end=end_ts.to_pydatetime(),
        interval=interval,
        auto_adjust=False,
        actions=False,
        prepost=request.include_extended_hours,
        progress=False,
        group_by="column",
        threads=True,
        multi_level_index=False,
    )

    if raw is None or raw.empty:
        raise ValueError(f"Yahoo returned no data for symbol '{request.symbol}'.")

    return raw


def fetch_alpaca_raw_bars(request: HistoricalDataRequest) -> pd.DataFrame:
    """
    Fetch raw historical stock bars from Alpaca.

    Important lesson point:
    - This is the authenticated API example for stocks / ETFs.
    - We keep provider-specific request mechanics here, not downstream.
    """
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest

    # Read credentials from environment variables so keys are not hard-coded.
    api_key = os.getenv("ALPACA_API_KEY") or os.getenv("APCA_API_KEY_ID")
    secret_key = os.getenv("ALPACA_SECRET_KEY") or os.getenv("APCA_API_SECRET_KEY")

    if not api_key or not secret_key:
        raise EnvironmentError(
            "Alpaca credentials not found. "
            "Set ALPACA_API_KEY / ALPACA_SECRET_KEY "
            "or APCA_API_KEY_ID / APCA_API_SECRET_KEY in your environment."
        )

    client = StockHistoricalDataClient(api_key=api_key, secret_key=secret_key)

    request_params = StockBarsRequest(
        symbol_or_symbols=request.symbol.upper(),
        timeframe=map_alpaca_timeframe(request.timeframe),
        start=coerce_timestamp(request.start).to_pydatetime(),
        end=coerce_timestamp(request.end).to_pydatetime(),
    )

    response = client.get_stock_bars(request_params)

    # Alpaca often exposes a .df property, which is the cleanest path.
    if hasattr(response, "df"):
        raw_df = response.df.copy()

        # If Alpaca returns a MultiIndex (e.g. multiple symbols),
        # try to reduce it to the requested symbol.
        if isinstance(raw_df.index, pd.MultiIndex):
            try:
                raw_df = raw_df.xs(request.symbol.upper(), level=0)
            except Exception:
                raw_df = raw_df.reset_index()

        return raw_df

    # Fallback path if the response structure differs.
    if hasattr(response, "data"):
        bars = response.data.get(request.symbol.upper(), [])
    elif isinstance(response, dict):
        bars = response.get(request.symbol.upper(), [])
    else:
        raise TypeError("Unexpected Alpaca response type.")

    rows = []
    for bar in bars:
        rows.append(
            {
                "Timestamp": getattr(bar, "timestamp", None),
                "Open": getattr(bar, "open", None),
                "High": getattr(bar, "high", None),
                "Low": getattr(bar, "low", None),
                "Close": getattr(bar, "close", None),
                "Volume": getattr(bar, "volume", 0),
            }
        )

    raw_df = pd.DataFrame(rows)

    if raw_df.empty:
        raise ValueError(f"Alpaca returned no data for symbol '{request.symbol}'.")

    return raw_df


def fetch_databento_raw_bars(request: HistoricalDataRequest) -> pd.DataFrame:
    """
    Fetch raw historical bars from Databento.

    Important lesson point:
    - This is the stronger futures-oriented API example in the lesson.
    - We keep Databento-specific configuration inside the connector layer.
    """
    import databento as db

    api_key = os.getenv("DATABENTO_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "Databento credentials not found. Set DATABENTO_API_KEY in your environment."
        )

    dataset = request.databento_dataset or "GLBX.MDP3"

    client = db.Historical(api_key)

    store = client.timeseries.get_range(
        dataset=dataset,
        symbols=request.symbol,
        schema=request.databento_schema,
        stype_in=request.databento_stype_in,
        start=coerce_timestamp(request.start),
        end=coerce_timestamp(request.end),
    )

    raw_df = store.to_df()

    # Databento often uses ts_event as the time field.
    # Reset index if needed so the Lesson 2 schema layer can normalise it cleanly.
    if isinstance(raw_df.index, pd.DatetimeIndex):
        raw_df = raw_df.reset_index()
    elif raw_df.index.name == "ts_event":
        raw_df = raw_df.reset_index()

    if raw_df is None or raw_df.empty:
        raise ValueError(f"Databento returned no data for symbol '{request.symbol}'.")

    return raw_df


# =========================================================
# SHARED CONNECTOR LAYER
# =========================================================

def fetch_raw_historical_bars(request: HistoricalDataRequest) -> pd.DataFrame:
    """
    Route the request to the correct provider-specific fetch function.

    Why this exists:
    - It gives the lesson one clean connector entry point.
    - Students can see that provider branching belongs here.
    """
    provider = request.provider.lower()

    if provider == "yahoo":
        return fetch_yahoo_raw_bars(request)

    if provider == "alpaca":
        return fetch_alpaca_raw_bars(request)

    if provider == "databento":
        return fetch_databento_raw_bars(request)

    raise ValueError(
        f"Unknown provider '{request.provider}'. "
        "Valid options are: yahoo, alpaca, databento."
    )


def load_standardised_historical_bars(
    request: HistoricalDataRequest,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    This is the key shared lesson function.

    It does two things:
    1. fetch raw provider output
    2. immediately pass it through the Lesson 2 schema layer

    This is the whole architecture point of Lesson 3:
    many providers, one internal contract.
    """
    raw_df = fetch_raw_historical_bars(request)

    standardised_df = normalise_standard_bars(
        raw_df=raw_df,
        symbol=request.symbol,
        timeframe=request.timeframe,
        provider=request.provider,
        source_symbol=request.symbol,
        output_timezone=request.output_timezone,
    )

    return raw_df, standardised_df


# =========================================================
# DEMO / LESSON-RUNNER FUNCTIONS
# =========================================================

def run_connector_demo(label: str, request: HistoricalDataRequest) -> None:
    """
    Run one full provider demo.

    Teaching sequence:
    1. request raw data
    2. show raw provider output
    3. show standardised internal output
    4. show schema report
    5. prove handoff into Renko
    """
    print_section_title(label)

    try:
        raw_df, standardised_df = load_standardised_historical_bars(request)

        print("RAW PROVIDER OUTPUT PREVIEW")
        print(raw_df.head())
        print()

        print("STANDARDISED INTERNAL OUTPUT")
        print(standardised_df.head())
        print()
        print_schema_report(standardised_df)

        # Prepare the subset expected by the Module 1 Renko engine.
        renko_input = prepare_renko_input(standardised_df)

        renko_config = RenkoConfig(
            brick_size=0.50,
            reversal_bricks=2,
            confirmation_timeframe="1-minute-close",
            price_column="Close",
            require_bar_close_confirmation=True,
        )

        renko_df = build_renko_engine(renko_input, renko_config)

        print("RENKO HANDOFF CHECK")
        print("-------------------")
        print(f"Standardised market rows: {len(standardised_df)}")
        print(f"Renko rows returned:      {len(renko_df)}")

        if not renko_df.empty:
            preview_cols = [
                "BrickTime",
                "BrickOpen",
                "BrickClose",
                "Direction",
                "BrickIndex",
                "IsReversal",
            ]
            preview_cols = [col for col in preview_cols if col in renko_df.columns]
            print(renko_df[preview_cols].head())
        else:
            print("No Renko bricks produced for this sample and brick size.")

        print()

    except Exception as exc:
        print("DEMO FAILED")
        print("-----------")
        print(exc)
        print()


def run_lesson_3_demo() -> None:
    """
    Main runnable lesson entry point.

    This is what students should run directly.
    It keeps the lesson visible, sequential, and obvious.
    """
    print_section_title("LESSON 3 — HISTORICAL DATA CONNECTOR DEMO")

    print(
        "This lesson shows how different historical providers can feed one internal data path.\n"
        "We fetch raw data from a provider, pass it through the Lesson 2 schema layer,\n"
        "inspect the standardised output, and then prove the handoff into the Module 1 Renko engine."
    )
    print()

    # -----------------------------------------------------
    # YAHOO REQUEST
    # -----------------------------------------------------
    # Use a recent rolling window for Yahoo intraday data.
    # This keeps the lesson runnable later instead of baking in an old fixed date.
    yahoo_end = pd.Timestamp.now(tz="UTC").floor("min")
    yahoo_start = yahoo_end - pd.Timedelta(days=5)

    yahoo_request = HistoricalDataRequest(
        provider="yahoo",
        symbol="SPY",
        timeframe="1m",
        start=yahoo_start,
        end=yahoo_end,
        include_extended_hours=False,
    )

    # -----------------------------------------------------
    # ALPACA REQUEST
    # -----------------------------------------------------
    # This one is fixed because Alpaca handles the requested
    # historical intraday range cleanly in the lesson context.
    alpaca_request = HistoricalDataRequest(
        provider="alpaca",
        symbol="AAPL",
        timeframe="1m",
        start="2026-01-05 14:30:00+00:00",
        end="2026-01-05 21:00:00+00:00",
        include_extended_hours=False,
    )

    # -----------------------------------------------------
    # DATABENTO REQUEST
    # -----------------------------------------------------
    # This is the futures example path for the lesson.
    databento_request = HistoricalDataRequest(
        provider="databento",
        symbol="ESH6",
        timeframe="1m",
        start="2026-01-05 00:00:00+00:00",
        end="2026-01-06 00:00:00+00:00",
        databento_dataset="GLBX.MDP3",
        databento_schema="ohlcv-1m",
        databento_stype_in="raw_symbol",
    )

    # Run each provider demo in sequence.
    run_connector_demo(
        "YAHOO DEMO — FREE HISTORICAL STOCK / ETF PATH",
        yahoo_request,
    )

    run_connector_demo(
        "ALPACA DEMO — AUTHENTICATED STOCK API PATH",
        alpaca_request,
    )

    run_connector_demo(
        "DATABENTO DEMO — FUTURES HISTORICAL DATA PATH",
        databento_request,
    )


# =========================================================
# SCRIPT ENTRY POINT
# =========================================================

if __name__ == "__main__":
    run_lesson_3_demo()