from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pprint import pprint

import pandas as pd


STANDARD_OUTPUT_COLUMNS = [
    "Open",
    "High",
    "Low",
    "Close",
    "Volume",
    "Symbol",
    "Timeframe",
    "Provider",
    "SourceSymbol",
]


@dataclass
class DataLayerBlueprint:
    module_name: str = "Module 2"
    component_name: str = "Data Layer"
    purpose: str = (
        "Turn provider-specific market data into one clean, standardised internal bar format "
        "that can feed the Renko engine and later modules safely."
    )
    upstream_input: str = "Raw historical or live provider data"
    downstream_output: str = "Standardised bar dataframe for internal system use"
    responsibilities: list[str] = field(
        default_factory=lambda: [
            "Receive source-specific market data",
            "Parse timestamps into a stable internal convention",
            "Clean and rename source-specific OHLCV fields",
            "Attach core metadata such as symbol, timeframe, provider",
            "Return one stable bot-ready dataframe contract",
        ]
    )
    not_responsible_for: list[str] = field(
        default_factory=lambda: [
            "Signal logic",
            "Risk decisions",
            "Order routing",
            "Strategy rules",
            "Random one-off provider hacks leaking into downstream modules",
        ]
    )
    flow_stages: list[str] = field(
        default_factory=lambda: [
            "Raw source data",
            "Cleaned provider-shaped data",
            "Standardised bot-ready data",
            "Renko-ready handoff",
        ]
    )


def print_blueprint() -> None:
    blueprint = DataLayerBlueprint()
    print("DATA LAYER BLUEPRINT")
    print("====================")
    for key, value in asdict(blueprint).items():
        print(f"{key}:")
        if isinstance(value, list):
            for item in value:
                print(f"  - {item}")
        else:
            print(f"  {value}")
    print()


def make_mock_public_source_df() -> pd.DataFrame:
    """
    Public-source style example:
    - DatetimeIndex
    - lower-case OHLCV field names
    - extra field included
    """
    idx = pd.date_range("2026-01-05 14:30:00", periods=5, freq="min", tz="UTC")
    return pd.DataFrame(
        {
            "open": [100.0, 100.3, 100.8, 101.4, 101.1],
            "high": [100.2, 100.7, 101.2, 101.5, 101.3],
            "low": [99.9, 100.2, 100.7, 101.0, 100.6],
            "close": [100.1, 100.6, 101.1, 101.2, 100.8],
            "volume": [1200, 1500, 1400, 1600, 1800],
            "extra_field": ["x1", "x2", "x3", "x4", "x5"],
        },
        index=idx,
    )


def make_mock_api_source_df() -> pd.DataFrame:
    """
    API-style example:
    - explicit timestamp column
    - shorthand OHLCV names
    - symbol field in raw source
    """
    return pd.DataFrame(
        {
            "ts_event": [
                "2026-01-05 14:30:00+00:00",
                "2026-01-05 14:31:00+00:00",
                "2026-01-05 14:32:00+00:00",
                "2026-01-05 14:33:00+00:00",
                "2026-01-05 14:34:00+00:00",
            ],
            "o": [100.0, 100.3, 100.8, 101.4, 101.1],
            "h": [100.2, 100.7, 101.2, 101.5, 101.3],
            "l": [99.9, 100.2, 100.7, 101.0, 100.6],
            "c": [100.1, 100.6, 101.1, 101.2, 100.8],
            "v": [1200, 1500, 1400, 1600, 1800],
            "raw_symbol": ["SPY", "SPY", "SPY", "SPY", "SPY"],
        }
    )


def clean_public_source_df(raw_df: pd.DataFrame) -> pd.DataFrame:
    cleaned = raw_df.copy().reset_index()
    cleaned = cleaned.rename(columns={"index": "Timestamp"})
    cleaned["Timestamp"] = pd.to_datetime(cleaned["Timestamp"], utc=True)
    cleaned = cleaned.rename(
        columns={
            "open": "Open",
            "high": "High",
            "low": "Low",
            "close": "Close",
            "volume": "Volume",
        }
    )
    cleaned = cleaned[["Timestamp", "Open", "High", "Low", "Close", "Volume"]]
    return cleaned


def clean_api_source_df(raw_df: pd.DataFrame) -> pd.DataFrame:
    cleaned = raw_df.copy()
    cleaned = cleaned.rename(
        columns={
            "ts_event": "Timestamp",
            "o": "Open",
            "h": "High",
            "l": "Low",
            "c": "Close",
            "v": "Volume",
        }
    )
    cleaned["Timestamp"] = pd.to_datetime(cleaned["Timestamp"], utc=True)
    cleaned = cleaned[["Timestamp", "Open", "High", "Low", "Close", "Volume"]]
    return cleaned


def standardise_bot_ready_df(
    cleaned_df: pd.DataFrame,
    *,
    symbol: str,
    timeframe: str,
    provider: str,
    source_symbol: str,
) -> pd.DataFrame:
    df = cleaned_df.copy()
    df = df.sort_values("Timestamp")
    df = df.drop_duplicates(subset=["Timestamp"], keep="last")

    numeric_cols = ["Open", "High", "Low", "Close", "Volume"]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["Timestamp", "Open", "High", "Low", "Close"])
    df["Symbol"] = symbol
    df["Timeframe"] = timeframe
    df["Provider"] = provider
    df["SourceSymbol"] = source_symbol

    df = df.set_index("Timestamp")
    df.index = pd.to_datetime(df.index, utc=True)
    df.index.name = "Timestamp"

    return df[STANDARD_OUTPUT_COLUMNS]


def prepare_renko_handoff_preview(df: pd.DataFrame) -> pd.DataFrame:
    return df[["Open", "High", "Low", "Close", "Volume"]].copy()


def walkthrough_provider_flow(
    raw_df: pd.DataFrame,
    *,
    provider_label: str,
    symbol: str,
    timeframe: str,
    source_symbol: str,
) -> None:
    print("=" * 100)
    print(f"PROVIDER FLOW DEMO: {provider_label}")
    print("=" * 100)

    print("\n1. RAW DATA")
    print(raw_df.head())
    print()

    if provider_label == "mock_public_source":
        cleaned = clean_public_source_df(raw_df)
    elif provider_label == "mock_api_source":
        cleaned = clean_api_source_df(raw_df)
    else:
        raise ValueError(f"Unknown provider label: {provider_label}")

    print("2. CLEANED DATA")
    print(cleaned.head())
    print()

    standardised = standardise_bot_ready_df(
        cleaned,
        symbol=symbol,
        timeframe=timeframe,
        provider=provider_label,
        source_symbol=source_symbol,
    )

    print("3. STANDARDISED BOT-READY DATA")
    print(standardised.head())
    print()

    renko_ready = prepare_renko_handoff_preview(standardised)
    print("4. RENKO-READY HANDOFF PREVIEW")
    print(renko_ready.head())
    print()
    print(f"Final columns: {list(standardised.columns)}")
    print(f"Index name: {standardised.index.name}")
    print()


if __name__ == "__main__":
    print_blueprint()

    public_df = make_mock_public_source_df()
    api_df = make_mock_api_source_df()

    walkthrough_provider_flow(
        public_df,
        provider_label="mock_public_source",
        symbol="SPY",
        timeframe="1m",
        source_symbol="SPY",
    )

    walkthrough_provider_flow(
        api_df,
        provider_label="mock_api_source",
        symbol="SPY",
        timeframe="1m",
        source_symbol="SPY",
    )