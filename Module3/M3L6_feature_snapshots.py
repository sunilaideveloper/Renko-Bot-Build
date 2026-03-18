"""
M3L6_feature_snapshots.py

Lesson purpose
--------------
This file demonstrates how to capture FEATURE SNAPSHOTS for explainability.

We already have a feature layer.
Now we want the bot to preserve what it saw at the moment an event occurred.

Key lesson idea
---------------
A snapshot is NOT a blind dump of the whole dataframe.
It is a compact, structured record of the analytical state at signal time.

Teaching note
-------------
This remains ONE runnable lesson file so the lesson is:
- easy to follow
- easy to run
- easy to narrate on screen
"""

from __future__ import annotations

import numpy as np
import pandas as pd


# =============================================================================
# SECTION 1 - SAMPLE CONFIRMED RENKO-STYLE INPUT
# =============================================================================
def build_sample_confirmed_bricks() -> pd.DataFrame:
    """
    Build a small confirmed Renko-style dataset for the lesson.

    This is the structural input that feeds the feature layer.
    """
    data = [
        # timestamp, brick_close, brick_direction, source_high, source_low, source_close
        ("2026-03-07 09:30:00", 100.0,  1, 100.8,  99.9, 100.5),
        ("2026-03-07 09:31:00", 101.0,  1, 101.7, 100.3, 101.2),
        ("2026-03-07 09:32:00", 102.0,  1, 102.8, 101.2, 102.3),
        ("2026-03-07 09:33:00", 103.0,  1, 103.7, 102.1, 103.1),
        ("2026-03-07 09:34:00", 102.0, -1, 103.2, 101.5, 101.9),
        ("2026-03-07 09:35:00", 101.0, -1, 102.2, 100.4, 100.8),
        ("2026-03-07 09:36:00", 100.0, -1, 101.1,  99.2,  99.6),
        ("2026-03-07 09:37:00", 101.0,  1, 101.8, 100.2, 101.3),
        ("2026-03-07 09:38:00", 102.0,  1, 102.9, 101.3, 102.4),
        ("2026-03-07 09:39:00", 103.0,  1, 103.8, 102.2, 103.3),
        ("2026-03-07 09:40:00", 104.0,  1, 104.9, 103.3, 104.4),
        ("2026-03-07 09:41:00", 105.0,  1, 105.9, 104.2, 105.2),
        ("2026-03-07 09:42:00", 104.0, -1, 105.1, 103.4, 103.8),
        ("2026-03-07 09:43:00", 105.0,  1, 105.8, 104.1, 105.1),
        ("2026-03-07 09:44:00", 106.0,  1, 106.8, 105.2, 106.0),
        ("2026-03-07 09:45:00", 107.0,  1, 107.9, 106.3, 107.3),
        ("2026-03-07 09:46:00", 108.0,  1, 108.9, 107.1, 108.4),
        ("2026-03-07 09:47:00", 107.0, -1, 108.2, 106.4, 106.8),
        ("2026-03-07 09:48:00", 106.0, -1, 107.1, 105.3, 105.9),
        ("2026-03-07 09:49:00", 105.0, -1, 106.0, 104.2, 104.8),
    ]

    df = pd.DataFrame(
        data,
        columns=[
            "timestamp",
            "brick_close",
            "brick_direction",
            "source_high",
            "source_low",
            "source_close",
        ],
    )

    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["brick_index"] = np.arange(1, len(df) + 1)

    # Build visible structural brick fields for easier on-screen teaching.
    brick_size = 1.0
    brick_open = []

    for i in range(len(df)):
        if i == 0:
            first_open = df.loc[i, "brick_close"] - (df.loc[i, "brick_direction"] * brick_size)
            brick_open.append(first_open)
        else:
            brick_open.append(df.loc[i - 1, "brick_close"])

    df["brick_open"] = brick_open
    df["brick_high"] = df[["brick_open", "brick_close"]].max(axis=1)
    df["brick_low"] = df[["brick_open", "brick_close"]].min(axis=1)
    df["brick_label"] = np.where(df["brick_direction"] == 1, "UP", "DOWN")

    return df[
        [
            "timestamp",
            "brick_index",
            "brick_open",
            "brick_high",
            "brick_low",
            "brick_close",
            "brick_direction",
            "brick_label",
            "source_high",
            "source_low",
            "source_close",
        ]
    ]


# =============================================================================
# SECTION 2 - VALIDATION HELPER
# =============================================================================
def require_columns(df: pd.DataFrame, required_columns: list[str], function_name: str) -> None:
    """
    Validate that required columns exist before a feature function runs.
    """
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValueError(f"{function_name} is missing required columns: {missing}")


# =============================================================================
# SECTION 3 - CORE FEATURE FUNCTIONS
# =============================================================================
def compute_moving_average_features(
    assembled_df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Core feature: moving averages in Renko space.
    """
    require_columns(assembled_df, ["brick_close"], "compute_moving_average_features")

    out = pd.DataFrame(index=assembled_df.index)
    out["ma_fast"] = assembled_df["brick_close"].rolling(window=fast_window, min_periods=1).mean()
    out["ma_slow"] = assembled_df["brick_close"].rolling(window=slow_window, min_periods=1).mean()
    out["ma_spread"] = out["ma_fast"] - out["ma_slow"]
    out["ma_fast_slope"] = out["ma_fast"].diff().fillna(0.0)

    return out


def compute_stochastic_features(
    assembled_df: pd.DataFrame,
    k_window: int,
    d_window: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Core feature: stochastic in Renko space.
    """
    require_columns(assembled_df, ["brick_close"], "compute_stochastic_features")

    out = pd.DataFrame(index=assembled_df.index)

    rolling_low = assembled_df["brick_close"].rolling(window=k_window, min_periods=1).min()
    rolling_high = assembled_df["brick_close"].rolling(window=k_window, min_periods=1).max()
    range_width = (rolling_high - rolling_low).replace(0, np.nan)

    out["stoch_k"] = ((assembled_df["brick_close"] - rolling_low) / range_width) * 100
    out["stoch_k"] = out["stoch_k"].fillna(50.0)
    out["stoch_d"] = out["stoch_k"].rolling(window=d_window, min_periods=1).mean()

    return out


def compute_atr_features(
    assembled_df: pd.DataFrame,
    atr_window: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Core feature: ATR-based volatility context.
    """
    require_columns(
        assembled_df,
        ["source_high", "source_low", "source_close"],
        "compute_atr_features",
    )

    out = pd.DataFrame(index=assembled_df.index)

    prev_source_close = assembled_df["source_close"].shift(1)

    tr_1 = assembled_df["source_high"] - assembled_df["source_low"]
    tr_2 = (assembled_df["source_high"] - prev_source_close).abs()
    tr_3 = (assembled_df["source_low"] - prev_source_close).abs()

    out["true_range"] = pd.concat([tr_1, tr_2, tr_3], axis=1).max(axis=1)
    out["atr"] = out["true_range"].rolling(window=atr_window, min_periods=1).mean()

    out["volatility_state"] = np.select(
        [
            out["true_range"] < out["atr"] * 0.9,
            out["true_range"] > out["atr"] * 1.1,
        ],
        [
            "CALM",
            "ELEVATED",
        ],
        default="NORMAL",
    )

    return out


def compute_trend_features(
    assembled_df: pd.DataFrame,
    **kwargs,
) -> pd.DataFrame:
    """
    Core feature: derived trend state from moving averages.
    """
    require_columns(
        assembled_df,
        ["ma_fast", "ma_slow", "ma_fast_slope"],
        "compute_trend_features",
    )

    out = pd.DataFrame(index=assembled_df.index)

    out["trend_bias"] = np.where(
        assembled_df["ma_fast"] > assembled_df["ma_slow"],
        "BULLISH",
        np.where(assembled_df["ma_fast"] < assembled_df["ma_slow"], "BEARISH", "NEUTRAL"),
    )

    out["ma_slope_state"] = np.where(
        assembled_df["ma_fast_slope"] > 0,
        "RISING",
        np.where(assembled_df["ma_fast_slope"] < 0, "FALLING", "FLAT"),
    )

    out["trend_alignment"] = np.select(
        [
            (out["trend_bias"] == "BULLISH") & (out["ma_slope_state"] == "RISING"),
            (out["trend_bias"] == "BEARISH") & (out["ma_slope_state"] == "FALLING"),
        ],
        [
            "BULLISH_ALIGNED",
            "BEARISH_ALIGNED",
        ],
        default="MIXED_OR_NEUTRAL",
    )

    return out


def calculate_run_length(direction_series: pd.Series) -> pd.Series:
    """
    Count consecutive bricks moving in the same direction.
    """
    run_lengths = []
    current_run = 0
    previous_direction = None

    for direction in direction_series:
        if direction == previous_direction:
            current_run += 1
        else:
            current_run = 1

        run_lengths.append(current_run)
        previous_direction = direction

    return pd.Series(run_lengths, index=direction_series.index)


def compute_momentum_features(
    assembled_df: pd.DataFrame,
    run_threshold: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Core feature: derived momentum context.
    """
    require_columns(
        assembled_df,
        ["brick_direction", "stoch_k", "stoch_d"],
        "compute_momentum_features",
    )

    out = pd.DataFrame(index=assembled_df.index)

    out["direction_run_length"] = calculate_run_length(assembled_df["brick_direction"])

    out["stoch_state"] = np.select(
        [
            assembled_df["stoch_k"] >= 80,
            assembled_df["stoch_k"] <= 20,
        ],
        [
            "HIGH_ZONE",
            "LOW_ZONE",
        ],
        default="MID_ZONE",
    )

    out["momentum_state"] = np.select(
        [
            (assembled_df["brick_direction"] == 1)
            & (out["direction_run_length"] >= run_threshold)
            & (assembled_df["stoch_k"] >= assembled_df["stoch_d"]),

            (assembled_df["brick_direction"] == -1)
            & (out["direction_run_length"] >= run_threshold)
            & (assembled_df["stoch_k"] <= assembled_df["stoch_d"]),

            (assembled_df["stoch_k"] >= 85),
            (assembled_df["stoch_k"] <= 15),
        ],
        [
            "UPWARD_MOMENTUM_BUILDING",
            "DOWNWARD_MOMENTUM_BUILDING",
            "UPWARD_STRETCHED",
            "DOWNWARD_STRETCHED",
        ],
        default="TRANSITIONAL",
    )

    return out


# =============================================================================
# SECTION 4 - OPTIONAL EXTENSION FEATURE
# =============================================================================
def compute_rsi_extension(
    assembled_df: pd.DataFrame,
    rsi_window: int,
    **kwargs,
) -> pd.DataFrame:
    """
    Optional extension feature: RSI in Renko space.

    This lets the lesson show that snapshot fields can expand when an extension
    feature is actually active.
    """
    require_columns(assembled_df, ["brick_close"], "compute_rsi_extension")

    out = pd.DataFrame(index=assembled_df.index)

    delta = assembled_df["brick_close"].diff().fillna(0.0)
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)

    avg_gain = gain.rolling(window=rsi_window, min_periods=1).mean()
    avg_loss = loss.rolling(window=rsi_window, min_periods=1).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    out["rsi"] = 100 - (100 / (1 + rs))
    out["rsi"] = out["rsi"].fillna(50.0)

    out["rsi_state"] = np.select(
        [
            out["rsi"] >= 70,
            out["rsi"] <= 30,
        ],
        [
            "RSI_HIGH",
            "RSI_LOW",
        ],
        default="RSI_MID",
    )

    return out


# =============================================================================
# SECTION 5 - REGISTRIES
# =============================================================================
def build_core_feature_registry() -> dict[str, dict]:
    """
    Build the core feature registry.

    Each registry entry includes snapshot_fields metadata so the lesson can
    demonstrate how snapshot design follows the active feature pack.
    """
    return {
        "moving_average": {
            "builder": compute_moving_average_features,
            "depends_on": [],
            "snapshot_fields": ["ma_fast", "ma_slow", "ma_spread"],
        },
        "stochastic": {
            "builder": compute_stochastic_features,
            "depends_on": [],
            "snapshot_fields": ["stoch_k", "stoch_d"],
        },
        "atr": {
            "builder": compute_atr_features,
            "depends_on": [],
            "snapshot_fields": ["atr", "volatility_state"],
        },
        "trend": {
            "builder": compute_trend_features,
            "depends_on": ["moving_average"],
            "snapshot_fields": ["trend_bias", "ma_slope_state", "trend_alignment"],
        },
        "momentum": {
            "builder": compute_momentum_features,
            "depends_on": ["stochastic"],
            "snapshot_fields": ["direction_run_length", "stoch_state", "momentum_state"],
        },
    }


def build_extension_feature_registry() -> dict[str, dict]:
    """
    Build the optional extension registry.

    We keep this small in the lesson because the focus is snapshot capture,
    not extension design.
    """
    return {
        "rsi_extension": {
            "builder": compute_rsi_extension,
            "depends_on": [],
            "snapshot_fields": ["rsi", "rsi_state"],
        }
    }


# =============================================================================
# SECTION 6 - REGISTRY HELPERS
# =============================================================================
def validate_requested_features(
    requested_features: list[str],
    registry: dict[str, dict],
) -> None:
    """
    Validate requested feature names.
    """
    invalid = [name for name in requested_features if name not in registry]
    if invalid:
        raise ValueError(f"Requested features are not registered: {invalid}")


def resolve_build_order(
    requested_features: list[str],
    registry: dict[str, dict],
) -> list[str]:
    """
    Resolve dependency-aware build order.
    """
    resolved = []
    visited = set()

    def visit(feature_name: str) -> None:
        if feature_name in visited:
            return

        visited.add(feature_name)

        for dependency in registry[feature_name]["depends_on"]:
            visit(dependency)

        if feature_name not in resolved:
            resolved.append(feature_name)

    for feature_name in requested_features:
        visit(feature_name)

    return resolved


def assemble_feature_pack_from_registry(
    base_df: pd.DataFrame,
    requested_features: list[str],
    combined_registry: dict[str, dict],
    settings: dict[str, int],
) -> tuple[pd.DataFrame, list[str]]:
    """
    Assemble the requested feature pack from the registry.
    """
    validate_requested_features(requested_features, combined_registry)
    build_order = resolve_build_order(requested_features, combined_registry)

    assembled_df = base_df.copy()

    for feature_name in build_order:
        builder = combined_registry[feature_name]["builder"]
        feature_block = builder(assembled_df, **settings)
        assembled_df = pd.concat([assembled_df, feature_block], axis=1)

    return assembled_df, build_order


# =============================================================================
# SECTION 7 - PLACEHOLDER EVENT LOGIC
# =============================================================================
def add_placeholder_signal_events(assembled_df: pd.DataFrame) -> pd.DataFrame:
    """
    Add placeholder signal events for the lesson.

    Important:
    ----------
    This is not the final strategy module.
    We only need a simple event trigger so we can demonstrate snapshot capture.

    Placeholder logic:
    - LONG_WATCH when bullish alignment + upward momentum + non-elevated volatility
    - SHORT_WATCH when bearish alignment + downward momentum + non-elevated volatility
    - otherwise NO_ACTION
    """
    require_columns(
        assembled_df,
        ["trend_alignment", "momentum_state", "volatility_state"],
        "add_placeholder_signal_events",
    )

    out = assembled_df.copy()

    long_condition = (
        (out["trend_alignment"] == "BULLISH_ALIGNED")
        & (out["momentum_state"] == "UPWARD_MOMENTUM_BUILDING")
        & (out["volatility_state"] != "ELEVATED")
    )

    short_condition = (
        (out["trend_alignment"] == "BEARISH_ALIGNED")
        & (out["momentum_state"] == "DOWNWARD_MOMENTUM_BUILDING")
        & (out["volatility_state"] != "ELEVATED")
    )

    out["signal_event"] = np.select(
        [long_condition, short_condition],
        ["LONG_WATCH", "SHORT_WATCH"],
        default="NO_ACTION",
    )

    return out


# =============================================================================
# SECTION 8 - SNAPSHOT HELPERS
# =============================================================================
def build_snapshot_field_list(
    active_features: list[str],
    registry: dict[str, dict],
) -> list[str]:
    """
    Build the list of fields to capture in each snapshot.

    We always include a few structural/event fields, then extend the list using
    the snapshot_fields metadata from the ACTIVE feature entries.
    """
    snapshot_fields = [
        "brick_index",
        "brick_close",
        "brick_label",
    ]

    for feature_name in active_features:
        snapshot_fields.extend(registry[feature_name]["snapshot_fields"])

    # Remove duplicates while preserving order.
    deduped_fields = []
    seen = set()

    for field in snapshot_fields:
        if field not in seen:
            deduped_fields.append(field)
            seen.add(field)

    return deduped_fields


def capture_feature_snapshots(
    assembled_df: pd.DataFrame,
    event_column: str,
    snapshot_fields: list[str],
) -> list[dict]:
    """
    Capture structured feature snapshots at event rows.

    Snapshot record structure:
    - event_timestamp
    - event_type
    - brick_index
    - snapshot_payload

    The payload is intentionally compact and only includes selected fields.
    """
    require_columns(assembled_df, [event_column], "capture_feature_snapshots")

    snapshots = []

    event_rows = assembled_df[assembled_df[event_column] != "NO_ACTION"].copy()

    for _, row in event_rows.iterrows():
        payload = {}

        for field in snapshot_fields:
            if field in row.index:
                value = row[field]

                # Convert numpy scalar values to standard Python values where possible.
                if isinstance(value, (np.generic,)):
                    value = value.item()

                # Convert pandas timestamps to ISO strings for clean printing/logging.
                if isinstance(value, pd.Timestamp):
                    value = value.isoformat()

                payload[field] = value

        snapshot_record = {
            "event_timestamp": row["timestamp"].isoformat(),
            "event_type": row[event_column],
            "brick_index": int(row["brick_index"]),
            "snapshot_payload": payload,
        }

        snapshots.append(snapshot_record)

    return snapshots


# =============================================================================
# SECTION 9 - DISPLAY HELPERS
# =============================================================================
def print_section_header(title: str) -> None:
    """
    Print a readable terminal divider.
    """
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_snapshot_records(snapshot_records: list[dict]) -> None:
    """
    Print snapshot records in a readable way for lesson demonstration.

    We print one record at a time so students can clearly see the event wrapper
    and the compact snapshot payload.
    """
    if not snapshot_records:
        print("No snapshot records captured.")
        return

    for i, record in enumerate(snapshot_records, start=1):
        print(f"\nSnapshot #{i}")
        print(f"  event_timestamp : {record['event_timestamp']}")
        print(f"  event_type      : {record['event_type']}")
        print(f"  brick_index     : {record['brick_index']}")
        print("  snapshot_payload:")
        for key, value in record["snapshot_payload"].items():
            print(f"    - {key}: {value}")


# =============================================================================
# SECTION 10 - MAIN LESSON DEMO
# =============================================================================
def main() -> None:
    """
    Run the Lesson 6 demonstration.

    We intentionally show:
    1. structural input
    2. active feature pack
    3. feature-enriched dataframe
    4. event rows
    5. selected snapshot fields
    6. final snapshot records
    """
    # -------------------------------------------------------------------------
    # Teaching settings
    # -------------------------------------------------------------------------
    settings = {
        "fast_window": 3,
        "slow_window": 5,
        "k_window": 5,
        "d_window": 3,
        "atr_window": 5,
        "run_threshold": 2,
        "rsi_window": 5,
    }

    # -------------------------------------------------------------------------
    # Build input and registries
    # -------------------------------------------------------------------------
    base_df = build_sample_confirmed_bricks()

    core_registry = build_core_feature_registry()
    extension_registry = build_extension_feature_registry()

    combined_registry = {}
    combined_registry.update(core_registry)
    combined_registry.update(extension_registry)

    # Active pack used in this lesson:
    # - core reference pack
    # - plus one optional extension to show snapshot field expansion
    active_feature_pack = [
        "moving_average",
        "stochastic",
        "atr",
        "trend",
        "momentum",
        "rsi_extension",
    ]

    print_section_header("STEP 1 - RAW CONFIRMED BRICK INPUT")
    print("This is the structural input feeding the feature layer.\n")
    print(
        base_df[
            [
                "timestamp",
                "brick_index",
                "brick_open",
                "brick_close",
                "brick_label",
                "source_high",
                "source_low",
                "source_close",
            ]
        ].to_string(index=False)
    )

    print_section_header("STEP 2 - ACTIVE FEATURE PACK")
    print("These are the active features for this lesson's build:")
    print(active_feature_pack)

    # -------------------------------------------------------------------------
    # Assemble active feature layer
    # -------------------------------------------------------------------------
    feature_df, build_order = assemble_feature_pack_from_registry(
        base_df=base_df,
        requested_features=active_feature_pack,
        combined_registry=combined_registry,
        settings=settings,
    )

    print_section_header("STEP 3 - RESOLVED BUILD ORDER")
    print("Dependency-aware build order:")
    print(build_order)

    print_section_header("STEP 4 - FEATURE-ENRICHED STRATEGY-FACING VIEW")
    print("This is the analytical layer before event snapshots are captured.\n")
    print(
        feature_df[
            [
                "timestamp",
                "brick_close",
                "trend_bias",
                "trend_alignment",
                "momentum_state",
                "volatility_state",
                "rsi_state",
                "ma_fast",
                "ma_slow",
                "stoch_k",
                "stoch_d",
                "atr",
                "rsi",
            ]
        ]
        .round(
            {
                "ma_fast": 2,
                "ma_slow": 2,
                "stoch_k": 2,
                "stoch_d": 2,
                "atr": 2,
                "rsi": 2,
            }
        )
        .to_string(index=False)
    )

    # -------------------------------------------------------------------------
    # Add placeholder events
    # -------------------------------------------------------------------------
    signal_df = add_placeholder_signal_events(feature_df)

    print_section_header("STEP 5 - DETECTED SIGNAL EVENT ROWS")
    print("Only rows with an event will have snapshots captured.\n")

    signal_rows = signal_df[signal_df["signal_event"] != "NO_ACTION"].copy()

    if signal_rows.empty:
        print("No event rows were found in this sample.")
    else:
        print(
            signal_rows[
                [
                    "timestamp",
                    "brick_index",
                    "brick_close",
                    "trend_alignment",
                    "momentum_state",
                    "volatility_state",
                    "rsi_state",
                    "signal_event",
                ]
            ].to_string(index=False)
        )

    # -------------------------------------------------------------------------
    # Build snapshot field list based on ACTIVE feature pack
    # -------------------------------------------------------------------------
    snapshot_fields = build_snapshot_field_list(
        active_features=active_feature_pack,
        registry=combined_registry,
    )

    print_section_header("STEP 6 - SELECTED SNAPSHOT FIELDS")
    print("Snapshot fields derived from the active feature pack:")
    print(snapshot_fields)

    # -------------------------------------------------------------------------
    # Capture snapshots
    # -------------------------------------------------------------------------
    snapshot_records = capture_feature_snapshots(
        assembled_df=signal_df,
        event_column="signal_event",
        snapshot_fields=snapshot_fields,
    )

    print_section_header("STEP 7 - FEATURE SNAPSHOT RECORDS")
    print("These are the compact explainability records captured at event time.")
    print_snapshot_records(snapshot_records)

    print_section_header("STEP 8 - LESSON TAKEAWAY")
    print("The full feature dataframe still exists for analysis.")
    print("But the bot now also captures smaller explanation records at event time.")
    print("\nThat means the system can preserve:")
    print("  - what event occurred")
    print("  - when it occurred")
    print("  - which analytical state existed at that moment")
    print("  - which active feature fields were relevant")
    print("\nThis is what makes the bot more audit-friendly and dashboard-ready.")


if __name__ == "__main__":
    main()