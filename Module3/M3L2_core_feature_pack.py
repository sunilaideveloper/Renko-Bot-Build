"""
M3L2_core_feature_pack.py

Lesson purpose
--------------
This file builds the CORE REFERENCE FEATURE PACK for Module 3.

In Lesson 1, we proved the architectural separation between:
1. confirmed bricks
2. features
3. signals

In Lesson 2, we now build the actual reference analytical pack that the
default bot will use going forward.

Reference pack included here
----------------------------
- Moving averages in Renko space
- Stochastic in Renko space
- ATR-based volatility context
- Trend direction features
- Momentum context features

Teaching note
-------------
This is a single runnable lesson file on purpose.

That keeps the lesson:
- easier to teach
- easier to follow
- easier to sequence
- easier for students to run and inspect

This is not yet the registry lesson.
This is not yet the extension lesson.
This is the clean core pack build.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


# =============================================================================
# SECTION 1 - BUILD A SAMPLE CONFIRMED RENKO-STYLE DATASET
# =============================================================================
def build_sample_confirmed_bricks() -> pd.DataFrame:
    """
    Create a small confirmed Renko-style dataset for teaching.

    Why include source_high/source_low/source_close?
    ------------------------------------------------
    The moving averages and stochastic in this lesson are calculated in
    Renko space from brick_close values.

    For ATR-based volatility context, we also carry forward a small amount
    of confirmation-bar range information aligned to each brick. That gives us
    a useful volatility context field without turning this lesson into a full
    upstream data-engineering exercise again.

    In the real project:
    - Module 2 provides clean source market data
    - Module 1 provides confirmed Renko output
    - Module 3 consumes that confirmed brick stream and selected aligned fields
    """
    data = [
        # timestamp, brick_close, brick_direction, source_high, source_low, source_close
        ("2026-03-03 09:30:00", 100.0,  1, 100.6,  99.7, 100.4),
        ("2026-03-03 09:31:00", 101.0,  1, 101.8, 100.2, 101.5),
        ("2026-03-03 09:32:00", 102.0,  1, 102.4, 101.1, 102.2),
        ("2026-03-03 09:33:00", 103.0,  1, 103.5, 102.3, 103.1),
        ("2026-03-03 09:34:00", 102.0, -1, 103.0, 101.4, 101.9),
        ("2026-03-03 09:35:00", 101.0, -1, 102.2, 100.3, 100.8),
        ("2026-03-03 09:36:00", 100.0, -1, 101.1,  99.2,  99.6),
        ("2026-03-03 09:37:00", 101.0,  1, 101.7, 100.1, 101.3),
        ("2026-03-03 09:38:00", 102.0,  1, 102.8, 101.2, 102.4),
        ("2026-03-03 09:39:00", 103.0,  1, 103.7, 102.1, 103.2),
        ("2026-03-03 09:40:00", 104.0,  1, 104.9, 103.4, 104.5),
        ("2026-03-03 09:41:00", 103.0, -1, 104.2, 102.5, 102.9),
        ("2026-03-03 09:42:00", 104.0,  1, 104.8, 103.1, 104.0),
        ("2026-03-03 09:43:00", 105.0,  1, 105.9, 104.3, 105.2),
        ("2026-03-03 09:44:00", 106.0,  1, 106.8, 105.2, 106.3),
        ("2026-03-03 09:45:00", 105.0, -1, 106.1, 104.4, 104.8),
        ("2026-03-03 09:46:00", 106.0,  1, 106.7, 105.0, 106.1),
        ("2026-03-03 09:47:00", 107.0,  1, 107.9, 106.3, 107.4),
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

    # Build a basic brick open from the previous brick close.
    # For the first row, use close - direction * 1.0 to create a sensible start.
    brick_size = 1.0
    brick_open = []

    for i in range(len(df)):
        if i == 0:
            first_open = df.loc[i, "brick_close"] - (df.loc[i, "brick_direction"] * brick_size)
            brick_open.append(first_open)
        else:
            brick_open.append(df.loc[i - 1, "brick_close"])

    df["brick_open"] = brick_open

    # These are simple structural fields that make the dataset easier to inspect.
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
# SECTION 2 - CORE FEATURE CALCULATIONS
# =============================================================================
def add_moving_average_features(
    df: pd.DataFrame,
    fast_window: int = 3,
    slow_window: int = 5,
) -> pd.DataFrame:
    """
    Add moving averages in Renko space.

    Important:
    ----------
    These are based on confirmed brick_close values, not ordinary bar closes.
    That keeps the MA logic aligned to the structural Renko representation.
    """
    out = df.copy()

    out["ma_fast"] = out["brick_close"].rolling(window=fast_window, min_periods=1).mean()
    out["ma_slow"] = out["brick_close"].rolling(window=slow_window, min_periods=1).mean()

    # MA spread is useful because later strategy logic may care about the
    # distance between faster and slower structure, not only the sign.
    out["ma_spread"] = out["ma_fast"] - out["ma_slow"]

    # Fast MA slope is a simple directional clue.
    # Positive = rising short-term structure
    # Negative = falling short-term structure
    out["ma_fast_slope"] = out["ma_fast"].diff().fillna(0.0)

    return out


def add_stochastic_features(
    df: pd.DataFrame,
    k_window: int = 5,
    d_window: int = 3,
) -> pd.DataFrame:
    """
    Add stochastic features in Renko space.

    We use the confirmed brick_close relative to the rolling Renko-space range.
    That gives us a compact measure of where current structure sits inside the
    recent structural window.

    %K formula:
        (close - rolling_low) / (rolling_high - rolling_low) * 100

    Guardrail:
    ----------
    If rolling_high == rolling_low, the denominator becomes zero.
    We handle that safely by replacing 0 with NaN, then filling the final
    stochastic value with 50.0 (a neutral midpoint).
    """
    out = df.copy()

    rolling_low = out["brick_close"].rolling(window=k_window, min_periods=1).min()
    rolling_high = out["brick_close"].rolling(window=k_window, min_periods=1).max()

    range_width = (rolling_high - rolling_low).replace(0, np.nan)

    out["stoch_k"] = ((out["brick_close"] - rolling_low) / range_width) * 100
    out["stoch_k"] = out["stoch_k"].fillna(50.0)

    # Smooth %K into %D to reduce noise in the teaching build.
    out["stoch_d"] = out["stoch_k"].rolling(window=d_window, min_periods=1).mean()

    return out


def add_atr_features(
    df: pd.DataFrame,
    atr_window: int = 5,
) -> pd.DataFrame:
    """
    Add ATR-based volatility context.

    In this teaching build, ATR is aligned to the confirmed brick stream using
    source_high/source_low/source_close values that correspond to the bar or
    confirmation context around each brick.

    True Range (TR) is the max of:
    - current high - current low
    - abs(current high - previous close)
    - abs(current low - previous close)

    ATR is then the rolling mean of TR for simplicity and transparency.
    """
    out = df.copy()

    prev_source_close = out["source_close"].shift(1)

    tr_1 = out["source_high"] - out["source_low"]
    tr_2 = (out["source_high"] - prev_source_close).abs()
    tr_3 = (out["source_low"] - prev_source_close).abs()

    out["true_range"] = pd.concat([tr_1, tr_2, tr_3], axis=1).max(axis=1)
    out["atr"] = out["true_range"].rolling(window=atr_window, min_periods=1).mean()

    # Volatility state is deliberately simple and readable for the course build.
    # It compares current TR against ATR to classify conditions.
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


# =============================================================================
# SECTION 3 - DERIVED TREND AND MOMENTUM FEATURES
# =============================================================================
def calculate_run_length(direction_series: pd.Series) -> pd.Series:
    """
    Count how many bricks in a row have moved in the same direction.

    Example:
    [1, 1, 1, -1, -1, 1] -> [1, 2, 3, 1, 2, 1]

    This is useful because recent directional persistence can act as a compact
    momentum-style feature later in the strategy layer.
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


def add_trend_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Derive trend direction features from the MA layer.

    These fields are useful because strategies often want clean state labels
    rather than repeatedly rebuilding them from raw indicator values.
    """
    out = df.copy()

    out["trend_bias"] = np.where(
        out["ma_fast"] > out["ma_slow"],
        "BULLISH",
        np.where(out["ma_fast"] < out["ma_slow"], "BEARISH", "NEUTRAL"),
    )

    out["ma_slope_state"] = np.where(
        out["ma_fast_slope"] > 0,
        "RISING",
        np.where(out["ma_fast_slope"] < 0, "FALLING", "FLAT"),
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


def add_momentum_features(
    df: pd.DataFrame,
    run_threshold: int = 2,
) -> pd.DataFrame:
    """
    Derive momentum context from:
    - stochastic state
    - brick direction persistence
    - readable labels

    This stays deliberately compact for the reference build.
    """
    out = df.copy()

    out["direction_run_length"] = calculate_run_length(out["brick_direction"])

    # A simple stochastic interpretation layer.
    # This is NOT treated as a direct signal. It is only analytical context.
    out["stoch_state"] = np.select(
        [
            out["stoch_k"] >= 80,
            out["stoch_k"] <= 20,
        ],
        [
            "HIGH_ZONE",
            "LOW_ZONE",
        ],
        default="MID_ZONE",
    )

    # Momentum state combines directional persistence with the Renko-space
    # stochastic location.
    out["momentum_state"] = np.select(
        [
            (out["brick_direction"] == 1)
            & (out["direction_run_length"] >= run_threshold)
            & (out["stoch_k"] >= out["stoch_d"]),

            (out["brick_direction"] == -1)
            & (out["direction_run_length"] >= run_threshold)
            & (out["stoch_k"] <= out["stoch_d"]),

            (out["stoch_k"] >= 85),
            (out["stoch_k"] <= 15),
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
# SECTION 4 - ASSEMBLE THE CORE FEATURE PACK
# =============================================================================
def build_core_feature_pack(
    df: pd.DataFrame,
    fast_window: int = 3,
    slow_window: int = 5,
    k_window: int = 5,
    d_window: int = 3,
    atr_window: int = 5,
    run_threshold: int = 2,
) -> pd.DataFrame:
    """
    Build the full core reference feature pack in sequence.

    Sequence matters because the lesson is teaching structure:
    1. moving averages
    2. stochastic
    3. ATR
    4. trend fields
    5. momentum fields
    """
    out = df.copy()

    out = add_moving_average_features(out, fast_window=fast_window, slow_window=slow_window)
    out = add_stochastic_features(out, k_window=k_window, d_window=d_window)
    out = add_atr_features(out, atr_window=atr_window)
    out = add_trend_features(out)
    out = add_momentum_features(out, run_threshold=run_threshold)

    return out


# =============================================================================
# SECTION 5 - DISPLAY HELPERS
# =============================================================================
def print_section_header(title: str) -> None:
    """Print a readable divider in the terminal."""
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_settings_summary(
    fast_window: int,
    slow_window: int,
    k_window: int,
    d_window: int,
    atr_window: int,
    run_threshold: int,
) -> None:
    """Print the reference settings used in this lesson."""
    print("Reference feature settings used in this lesson:")
    print(f"  fast_window   = {fast_window}")
    print(f"  slow_window   = {slow_window}")
    print(f"  k_window      = {k_window}")
    print(f"  d_window      = {d_window}")
    print(f"  atr_window    = {atr_window}")
    print(f"  run_threshold = {run_threshold}")


# =============================================================================
# SECTION 6 - MAIN LESSON DEMO
# =============================================================================
def main() -> None:
    """
    Run the Lesson 2 core feature pack demonstration.

    The terminal output is broken into clear stages so students can see:
    - the raw confirmed brick layer
    - the raw feature values
    - the derived state layer
    - the final strategy-facing analytical output
    """
    # -------------------------------------------------------------------------
    # Declare reference settings for the teaching build.
    # These are not sacred universal truths. They are stable defaults for
    # the course build so students can follow one declared path.
    # -------------------------------------------------------------------------
    fast_window = 3
    slow_window = 5
    k_window = 5
    d_window = 3
    atr_window = 5
    run_threshold = 2

    # -------------------------------------------------------------------------
    # STEP 1: Build the confirmed brick dataset
    # -------------------------------------------------------------------------
    bricks_df = build_sample_confirmed_bricks()

    print_section_header("STEP 1 - RAW CONFIRMED BRICK LAYER")
    print_settings_summary(
        fast_window=fast_window,
        slow_window=slow_window,
        k_window=k_window,
        d_window=d_window,
        atr_window=atr_window,
        run_threshold=run_threshold,
    )
    print("\nThese columns are structural. We have not added the analytical layer yet.\n")
    print(
        bricks_df[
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

    # -------------------------------------------------------------------------
    # STEP 2: Build the full core feature pack
    # -------------------------------------------------------------------------
    feature_df = build_core_feature_pack(
        bricks_df,
        fast_window=fast_window,
        slow_window=slow_window,
        k_window=k_window,
        d_window=d_window,
        atr_window=atr_window,
        run_threshold=run_threshold,
    )

    print_section_header("STEP 2 - CORE FEATURE VALUES")
    print("We now add the raw feature values that describe direction, momentum, and volatility.\n")
    print(
        feature_df[
            [
                "timestamp",
                "brick_close",
                "ma_fast",
                "ma_slow",
                "ma_spread",
                "stoch_k",
                "stoch_d",
                "true_range",
                "atr",
            ]
        ]
        .round(
            {
                "ma_fast": 2,
                "ma_slow": 2,
                "ma_spread": 2,
                "stoch_k": 2,
                "stoch_d": 2,
                "true_range": 2,
                "atr": 2,
            }
        )
        .to_string(index=False)
    )

    print_section_header("STEP 3 - DERIVED STATE FEATURES")
    print("These fields convert raw indicator values into cleaner analytical state labels.\n")
    print(
        feature_df[
            [
                "timestamp",
                "brick_close",
                "trend_bias",
                "ma_slope_state",
                "trend_alignment",
                "stoch_state",
                "direction_run_length",
                "momentum_state",
                "volatility_state",
            ]
        ].to_string(index=False)
    )

    print_section_header("STEP 4 - FINAL STRATEGY-FACING FEATURE VIEW")
    print("This is the kind of feature-enriched output the strategy layer can consume later.\n")
    print(
        feature_df[
            [
                "timestamp",
                "brick_close",
                "trend_bias",
                "trend_alignment",
                "momentum_state",
                "volatility_state",
                "ma_fast",
                "ma_slow",
                "stoch_k",
                "stoch_d",
                "atr",
            ]
        ]
        .round(
            {
                "ma_fast": 2,
                "ma_slow": 2,
                "stoch_k": 2,
                "stoch_d": 2,
                "atr": 2,
            }
        )
        .to_string(index=False)
    )

    print_section_header("LESSON 2 TAKEAWAY")
    print("The confirmed Renko stream has now been transformed into a reusable analytical layer.")
    print("The reference feature pack now provides:")
    print("  - moving average context")
    print("  - stochastic momentum context")
    print("  - ATR-based volatility context")
    print("  - derived trend state")
    print("  - derived momentum state")
    print("\nThis is the core feature interface that later modules can consume cleanly.")


if __name__ == "__main__":
    main()