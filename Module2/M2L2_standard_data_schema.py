# M2L2_standard_data_schema.py

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pandas as pd

from M1L1L2L3_renko_engine import RenkoConfig, build_renko_engine


STANDARD_SCHEMA_COLUMNS = [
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
class StandardBarSchema:
    index_name: str = "Timestamp"
    timezone_standard: str = "UTC"
    required_price_columns: tuple[str, ...] = ("Open", "High", "Low", "Close")
    optional_numeric_columns: tuple[str, ...] = ("Volume",)
    metadata_columns: tuple[str, ...] = ("Symbol", "Timeframe", "Provider", "SourceSymbol")


def _flatten_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Flatten MultiIndex columns if a provider returns them.
    """
    output = df.copy()

    if isinstance(output.columns, pd.MultiIndex):
        output.columns = [
            "_".join([str(x) for x in col if str(x) != ""]).strip("_")
            for col in output.columns.to_flat_index()
        ]

    return output


def _find_timestamp_column(df: pd.DataFrame) -> str:
    """
    Find the timestamp column in a provider-shaped dataframe.
    """
    candidates = [
        "Timestamp",
        "timestamp",
        "Datetime",
        "datetime",
        "Date",
        "date",
        "time",
        "Time",
        "ts_event",
        "ts_recv",
    ]

    for candidate in candidates:
        if candidate in df.columns:
            return candidate

    raise ValueError(
        "No timestamp column could be identified. "
        f"Expected one of: {candidates}"
    )


def _rename_to_internal_schema(df: pd.DataFrame) -> pd.DataFrame:
    """
    Map common provider field names into the internal schema naming convention.
    """
    rename_map = {
        "open": "Open",
        "o": "Open",
        "high": "High",
        "h": "High",
        "low": "Low",
        "l": "Low",
        "close": "Close",
        "c": "Close",
        "volume": "Volume",
        "v": "Volume",
        "symbol": "Symbol",
        "ticker": "Symbol",
        "timeframe": "Timeframe",
        "provider": "Provider",
        "sourcesymbol": "SourceSymbol",
        "source_symbol": "SourceSymbol",
        "raw_symbol": "SourceSymbol",
    }

    renamed = {}
    for col in df.columns:
        col_str = str(col)
        lower = col_str.lower()
        if lower in rename_map:
            renamed[col] = rename_map[lower]
        else:
            renamed[col] = col_str

    return df.rename(columns=renamed)


def normalise_standard_bars(
    raw_df: pd.DataFrame,
    *,
    symbol: str,
    timeframe: str,
    provider: str,
    source_symbol: Optional[str] = None,
    output_timezone: str = "UTC",
) -> pd.DataFrame:
    """
    Convert provider-shaped raw bars into the course's internal standard schema.
    """
    if raw_df is None or raw_df.empty:
        raise ValueError("raw_df is empty. Cannot build a standard schema from no data.")

    df = raw_df.copy()
    df = _flatten_columns(df)

    # If the provider already uses a DatetimeIndex, turn it into a timestamp column first.
    if isinstance(df.index, pd.DatetimeIndex):
        df = df.reset_index()
        first_col = df.columns[0]
        df = df.rename(columns={first_col: "Timestamp"})
    else:
        ts_col = _find_timestamp_column(df)
        df = df.rename(columns={ts_col: "Timestamp"})

    df = _rename_to_internal_schema(df)

    if "Volume" not in df.columns:
        df["Volume"] = 0

    required_fields = ["Timestamp", "Open", "High", "Low", "Close", "Volume"]
    missing = [field for field in required_fields if field not in df.columns]
    if missing:
        raise ValueError(
            f"Missing required fields after normalisation: {missing}. "
            f"Columns available: {list(df.columns)}"
        )

    df["Timestamp"] = pd.to_datetime(df["Timestamp"], utc=True, errors="coerce")

    numeric_cols = ["Open", "High", "Low", "Close", "Volume"]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["Timestamp", "Open", "High", "Low", "Close"])
    df = df.sort_values("Timestamp")
    df = df.drop_duplicates(subset=["Timestamp"], keep="last")

    df["Symbol"] = symbol.upper()
    df["Timeframe"] = timeframe
    df["Provider"] = provider.lower()
    df["SourceSymbol"] = source_symbol or symbol

    df = df.set_index("Timestamp")
    df.index = pd.to_datetime(df.index, utc=True)

    if output_timezone.upper() != "UTC":
        df.index = df.index.tz_convert(output_timezone)

    df.index.name = "Timestamp"

    output = df[STANDARD_SCHEMA_COLUMNS].copy()
    assert_standard_bar_schema(output)

    return output


def assert_standard_bar_schema(df: pd.DataFrame) -> None:
    """
    Hard validation that the dataframe matches the internal standard contract.
    """
    schema = StandardBarSchema()

    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError("Standard schema error: index must be a DatetimeIndex.")

    if df.index.name != schema.index_name:
        raise ValueError(
            f"Standard schema error: index name must be '{schema.index_name}', "
            f"but got '{df.index.name}'."
        )

    if df.index.tz is None:
        raise ValueError("Standard schema error: timestamps must be timezone-aware.")

    if not df.index.is_monotonic_increasing:
        raise ValueError("Standard schema error: timestamps must be sorted ascending.")

    if df.index.duplicated().any():
        raise ValueError("Standard schema error: duplicate timestamps detected.")

    missing_columns = [col for col in STANDARD_SCHEMA_COLUMNS if col not in df.columns]
    if missing_columns:
        raise ValueError(
            f"Standard schema error: missing columns {missing_columns}."
        )

    for col in schema.required_price_columns + schema.optional_numeric_columns:
        if not pd.api.types.is_numeric_dtype(df[col]):
            raise ValueError(
                f"Standard schema error: column '{col}' must be numeric."
            )

    if df[["Open", "High", "Low", "Close"]].isna().any().any():
        raise ValueError("Standard schema error: OHLC columns contain missing values.")


def build_schema_report(df: pd.DataFrame) -> dict:
    """
    Produce a clean readable report for the lesson output.
    """
    assert_standard_bar_schema(df)

    report = {
        "rows": int(len(df)),
        "index_name": df.index.name,
        "timezone": str(df.index.tz),
        "start": str(df.index.min()) if not df.empty else None,
        "end": str(df.index.max()) if not df.empty else None,
        "columns": list(df.columns),
        "symbol": str(df["Symbol"].iloc[0]) if not df.empty else None,
        "timeframe": str(df["Timeframe"].iloc[0]) if not df.empty else None,
        "provider": str(df["Provider"].iloc[0]) if not df.empty else None,
        "duplicate_timestamps": int(df.index.duplicated().sum()),
    }
    return report


def print_schema_report(df: pd.DataFrame) -> None:
    report = build_schema_report(df)
    print("SCHEMA REPORT")
    print("-------------")
    for key, value in report.items():
        print(f"{key}: {value}")
    print()


def prepare_renko_input(df: pd.DataFrame) -> pd.DataFrame:
    """
    Trim the standard schema down to the OHLCV structure the Module 1 Renko engine expects.
    """
    assert_standard_bar_schema(df)

    renko_input = df[["Open", "High", "Low", "Close", "Volume"]].copy()
    renko_input.index = pd.to_datetime(renko_input.index, utc=True)
    renko_input.index.name = "Timestamp"
    return renko_input


def make_provider_a_raw_df() -> pd.DataFrame:
    """
    Example 1:
    lower-case field names + DatetimeIndex
    """
    idx = pd.date_range("2026-01-05 14:30:00", periods=7, freq="min", tz="UTC")

    return pd.DataFrame(
        {
            "open": [100.0, 100.2, 100.8, 101.5, 101.2, 99.4, 98.8],
            "high": [100.2, 100.6, 101.3, 101.7, 101.4, 99.9, 99.1],
            "low": [99.9, 100.1, 100.7, 101.0, 100.8, 99.0, 98.4],
            "close": [100.1, 100.5, 101.2, 101.1, 99.2, 98.6, 99.7],
            "volume": [1200, 1300, 1500, 1600, 1800, 2000, 1700],
        },
        index=idx,
    )


def make_provider_b_raw_df() -> pd.DataFrame:
    """
    Example 2:
    shorthand field names + explicit timestamp column
    Same market information as provider A, different raw shape
    """
    return pd.DataFrame(
        {
            "ts_event": [
                "2026-01-05 14:30:00+00:00",
                "2026-01-05 14:31:00+00:00",
                "2026-01-05 14:32:00+00:00",
                "2026-01-05 14:33:00+00:00",
                "2026-01-05 14:34:00+00:00",
                "2026-01-05 14:35:00+00:00",
                "2026-01-05 14:36:00+00:00",
            ],
            "o": [100.0, 100.2, 100.8, 101.5, 101.2, 99.4, 98.8],
            "h": [100.2, 100.6, 101.3, 101.7, 101.4, 99.9, 99.1],
            "l": [99.9, 100.1, 100.7, 101.0, 100.8, 99.0, 98.4],
            "c": [100.1, 100.5, 101.2, 101.1, 99.2, 98.6, 99.7],
            "v": [1200, 1300, 1500, 1600, 1800, 2000, 1700],
        }
    )


def print_section_title(title: str) -> None:
    print("=" * 100)
    print(title)
    print("=" * 100)


def run_schema_demo(raw_df: pd.DataFrame, provider_name: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    print_section_title(f"SCHEMA DEMO: {provider_name}")

    print("RAW INPUT")
    print(raw_df.head())
    print()

    standardised = normalise_standard_bars(
        raw_df,
        symbol="SPY",
        timeframe="1m",
        provider=provider_name,
        source_symbol="SPY",
        output_timezone="UTC",
    )

    print("STANDARDISED OUTPUT")
    print(standardised.head())
    print()
    print_schema_report(standardised)

    renko_input = prepare_renko_input(standardised)

    renko_config = RenkoConfig(
        brick_size=1.0,
        reversal_bricks=2,
        confirmation_timeframe="1-minute-close",
        price_column="Close",
        require_bar_close_confirmation=True,
    )

    renko_output = build_renko_engine(renko_input, renko_config)

    print("RENKO OUTPUT PREVIEW")
    if renko_output.empty:
        print("No Renko bricks produced.")
    else:
        preview_cols = [
            "BrickTime",
            "BrickOpen",
            "BrickClose",
            "Direction",
            "BrickIndex",
            "IsReversal",
        ]
        preview_cols = [col for col in preview_cols if col in renko_output.columns]
        print(renko_output[preview_cols])
    print()

    return standardised, renko_output


def run_lesson_2_demo() -> None:
    print_section_title("LESSON 2 — STANDARD DATA SCHEMA DEMO")

    print(
        "This demo proves that two differently shaped raw inputs can be normalised into\n"
        "one internal schema and then passed cleanly into the Module 1 Renko engine."
    )
    print()

    provider_a_raw = make_provider_a_raw_df()
    provider_b_raw = make_provider_b_raw_df()

    std_a, renko_a = run_schema_demo(provider_a_raw, "provider_a")
    std_b, renko_b = run_schema_demo(provider_b_raw, "provider_b")

    print_section_title("SOURCE-AGNOSTIC CHECK")
    same_bar_values = std_a[["Open", "High", "Low", "Close", "Volume"]].equals(
        std_b[["Open", "High", "Low", "Close", "Volume"]]
    )
    print("Standardised OHLCV values match:", same_bar_values)

    # Renko outputs may differ only if upstream standardisation differed.
    # Here they should match because the market data is the same.
    print("Renko outputs match:", renko_a.equals(renko_b))
    print()

    print(
        "Conclusion:\n"
        "The schema layer has done its job. The raw provider shapes were different,\n"
        "but the internal bot-ready output is the same."
    )


if __name__ == "__main__":
    run_lesson_2_demo()