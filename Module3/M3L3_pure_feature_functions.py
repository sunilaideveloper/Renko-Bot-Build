"""
M3L3_pure_feature_functions.py

Lesson purpose
--------------
This file refactors the Lesson 2 core feature pack into PURE, REUSABLE
feature functions.

The goal is not to change what the feature layer does.
The goal is to improve HOW it is built.

What this lesson demonstrates
-----------------------------
1. Each feature function takes explicit inputs
2. Each feature function returns explicit outputs
3. No feature function relies on hidden global state
4. No feature function quietly mutates the original input dataframe
5. The final feature pack is assembled through one clean composition layer

Teaching note
-------------
This stays as ONE runnable lesson file on purpose so the teaching flow remains:
- clear
- visible
- sequential
- easy to demonstrate on screen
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

    This is the same kind of structural input the feature layer is expected
    to consume. In the wider project, the upstream source would be:
    - Module 2 clean data layer
    - Module 1 confirmed Renko engine
    """
    data = [
        # timestamp, brick_close, brick_direction, source_high, source_low, source_close
        ("2026-03-04 09:30:00", 100.0,  1, 100.7,  99.8, 100.5),
        ("2026-03-04 09:31:00", 101.0,  1, 101.9, 100.3, 101.4),
        ("2026-03-04 09:32:00", 102.0,  1, 102.6, 101.2, 102.3),
        ("2026-03-04 09:33:00", 101.0, -1, 102.1, 100.5, 100.9),
        ("2026-03-04 09:34:00", 100.0, -1, 101.2,  99.1,  99.6),
        ("2026-03-04 09:35:00", 101.0,  1, 101.8, 100.2, 101.3),
        ("2026-03-04 09:36:00", 102.0,  1, 102.9, 101.1, 102.5),
        ("2026-03-04 09:37:00", 103.0,  1, 103.8, 102.3, 103.2),
        ("2026-03-04 09:38:00", 104.0,  1, 104.9, 103.4, 104.6),
        ("2026-03-04 09:39:00", 103.0, -1, 104.3, 102.4, 102.8),
        ("2026-03-04 09:40:00", 104.0,  1, 104.8, 103.2, 104.1),
        ("2026-03-04 09:41:00", 105.0,  1, 105.9, 104.2, 105.4),
        ("2026-03-04 09:42:00", 106.0,  1, 106.7, 105.3, 106.1),
        ("2026-03-04 09:43:00", 105.0, -1, 106.2, 104.5, 104.9),
        ("2026-03-04 09:44:00", 106.0,  1, 106.8, 105.2, 106.0),
        ("2026-03-04 09:45:00", 107.0,  1, 107.8, 106.1, 107.3),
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

    # Build a simple brick_open field from the previous brick_close.
    # This is just for teaching visibility when we print the structural layer.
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
# SECTION 2 - INPUT VALIDATION
# =============================================================================
def require_columns(df: pd.DataFrame, required_columns: list[str], function_name: str) -> None:
    """
    Validate that the input dataframe contains the columns a feature function
    explicitly depends on.

    Why this matters:
    -----------------
    A pure, reusable function should not quietly assume things.
    It should declare what it needs.
    """
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValueError(
            f"{function_name} is missing required columns: {missing}"
        )


# =============================================================================
# SECTION 3 - PURE FEATURE FUNCTIONS
# =============================================================================
def compute_moving_average_features(
    df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
) -> pd.DataFrame:
    """
    Compute moving average features in Renko space.

    Pure function behaviour:
    ------------------------
    - takes explicit inputs
    - validates required columns
    - returns only MA-related outputs
    - does not mutate the original input dataframe
    """
    require_columns(df, ["brick_close"], "compute_moving_average_features")

    out = pd.DataFrame(index=df.index)

    # Moving averages are based on confirmed Renko brick_close values.
    out["ma_fast"] = df["brick_close"].rolling(window=fast_window, min_periods=1).mean()
    out["ma_slow"] = df["brick_close"].rolling(window=slow_window, min_periods=1).mean()

    # Spread helps later logic understand separation, not only direction.
    out["ma_spread"] = out["ma_fast"] - out["ma_slow"]

    # Slope is a simple short-term directional clue.
    out["ma_fast_slope"] = out["ma_fast"].diff().fillna(0.0)

    return out


def compute_stochastic_features(
    df: pd.DataFrame,
    k_window: int,
    d_window: int,
) -> pd.DataFrame:
    """
    Compute stochastic features in Renko space.

    Pure function behaviour:
    ------------------------
    - uses brick_close explicitly
    - returns only stochastic-related outputs
    - does not assume trend fields or strategy logic exist
    """
    require_columns(df, ["brick_close"], "compute_stochastic_features")

    out = pd.DataFrame(index=df.index)

    rolling_low = df["brick_close"].rolling(window=k_window, min_periods=1).min()
    rolling_high = df["brick_close"].rolling(window=k_window, min_periods=1).max()
    range_width = (rolling_high - rolling_low).replace(0, np.nan)

    out["stoch_k"] = ((df["brick_close"] - rolling_low) / range_width) * 100
    out["stoch_k"] = out["stoch_k"].fillna(50.0)
    out["stoch_d"] = out["stoch_k"].rolling(window=d_window, min_periods=1).mean()

    return out


def compute_atr_features(
    df: pd.DataFrame,
    atr_window: int,
) -> pd.DataFrame:
    """
    Compute ATR-based volatility context aligned to the confirmed brick stream.

    Pure function behaviour:
    ------------------------
    - explicitly depends on source_high/source_low/source_close
    - returns only ATR-related outputs
    - does not reach into unrelated columns behind the scenes
    """
    require_columns(
        df,
        ["source_high", "source_low", "source_close"],
        "compute_atr_features",
    )

    out = pd.DataFrame(index=df.index)

    prev_source_close = df["source_close"].shift(1)

    tr_1 = df["source_high"] - df["source_low"]
    tr_2 = (df["source_high"] - prev_source_close).abs()
    tr_3 = (df["source_low"] - prev_source_close).abs()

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
    ma_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Compute derived trend state from the moving average outputs.

    Important design point:
    -----------------------
    This function takes the moving average OUTPUTS as inputs.
    That keeps the dependency chain explicit.

    It does not quietly assume ma_fast and ma_slow exist somewhere else.
    """
    require_columns(
        ma_df,
        ["ma_fast", "ma_slow", "ma_fast_slope"],
        "compute_trend_features",
    )

    out = pd.DataFrame(index=ma_df.index)

    out["trend_bias"] = np.where(
        ma_df["ma_fast"] > ma_df["ma_slow"],
        "BULLISH",
        np.where(ma_df["ma_fast"] < ma_df["ma_slow"], "BEARISH", "NEUTRAL"),
    )

    out["ma_slope_state"] = np.where(
        ma_df["ma_fast_slope"] > 0,
        "RISING",
        np.where(ma_df["ma_fast_slope"] < 0, "FALLING", "FLAT"),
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
    Count how many consecutive bricks have moved in the same direction.

    Example:
    [1, 1, 1, -1, -1, 1] -> [1, 2, 3, 1, 2, 1]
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
    brick_df: pd.DataFrame,
    stoch_df: pd.DataFrame,
    run_threshold: int,
) -> pd.DataFrame:
    """
    Compute momentum context from:
    - brick direction persistence
    - stochastic position/smoothing relationship

    Important design point:
    -----------------------
    This function takes exactly the inputs it needs:
    - structural brick direction from brick_df
    - stochastic outputs from stoch_df

    It does NOT quietly pull these from a globally mutated dataframe.
    """
    require_columns(
        brick_df,
        ["brick_direction"],
        "compute_momentum_features (brick_df)",
    )
    require_columns(
        stoch_df,
        ["stoch_k", "stoch_d"],
        "compute_momentum_features (stoch_df)",
    )

    out = pd.DataFrame(index=brick_df.index)

    out["direction_run_length"] = calculate_run_length(brick_df["brick_direction"])

    out["stoch_state"] = np.select(
        [
            stoch_df["stoch_k"] >= 80,
            stoch_df["stoch_k"] <= 20,
        ],
        [
            "HIGH_ZONE",
            "LOW_ZONE",
        ],
        default="MID_ZONE",
    )

    out["momentum_state"] = np.select(
        [
            (brick_df["brick_direction"] == 1)
            & (out["direction_run_length"] >= run_threshold)
            & (stoch_df["stoch_k"] >= stoch_df["stoch_d"]),

            (brick_df["brick_direction"] == -1)
            & (out["direction_run_length"] >= run_threshold)
            & (stoch_df["stoch_k"] <= stoch_df["stoch_d"]),

            (stoch_df["stoch_k"] >= 85),
            (stoch_df["stoch_k"] <= 15),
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
# SECTION 4 - CLEAN ASSEMBLY LAYER
# =============================================================================
def assemble_core_feature_pack(
    brick_df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    k_window: int,
    d_window: int,
    atr_window: int,
    run_threshold: int,
) -> pd.DataFrame:
    """
    Assemble the core feature pack from pure feature functions.

    This function is NOT doing all the calculations itself.
    It is composing the outputs of smaller, cleaner functions.

    That is the architectural upgrade of Lesson 3.
    """
    ma_df = compute_moving_average_features(
        brick_df,
        fast_window=fast_window,
        slow_window=slow_window,
    )

    stoch_df = compute_stochastic_features(
        brick_df,
        k_window=k_window,
        d_window=d_window,
    )

    atr_df = compute_atr_features(
        brick_df,
        atr_window=atr_window,
    )

    trend_df = compute_trend_features(ma_df)
    momentum_df = compute_momentum_features(
        brick_df=brick_df,
        stoch_df=stoch_df,
        run_threshold=run_threshold,
    )

    # Concatenate the original structural input with each pure output block.
    assembled_df = pd.concat(
        [
            brick_df.copy(),
            ma_df,
            stoch_df,
            atr_df,
            trend_df,
            momentum_df,
        ],
        axis=1,
    )

    return assembled_df


# =============================================================================
# SECTION 5 - DISPLAY HELPERS
# =============================================================================
def print_section_header(title: str) -> None:
    """Print a readable divider for terminal output."""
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
    """Display the reference settings used in this lesson."""
    print("Reference settings used in this lesson:")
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
    Run the full Lesson 3 demonstration.

    The output is intentionally shown in stages so students can SEE:
    - the raw input
    - the output of each pure function
    - the final assembled feature pack
    - proof that the original input dataframe was not silently changed
    """
    # -------------------------------------------------------------------------
    # Reference teaching defaults
    # -------------------------------------------------------------------------
    fast_window = 3
    slow_window = 5
    k_window = 5
    d_window = 3
    atr_window = 5
    run_threshold = 2

    # -------------------------------------------------------------------------
    # Step 1: Build the raw structural input
    # -------------------------------------------------------------------------
    brick_df = build_sample_confirmed_bricks()

    # Keep a copy of the input so we can prove later that pure functions
    # did not silently mutate it.
    brick_df_before = brick_df.copy(deep=True)

    print_section_header("STEP 1 - RAW CONFIRMED BRICK INPUT")
    print_settings_summary(
        fast_window=fast_window,
        slow_window=slow_window,
        k_window=k_window,
        d_window=d_window,
        atr_window=atr_window,
        run_threshold=run_threshold,
    )
    print("\nThis is the structural input passed into the feature layer.\n")
    print(
        brick_df[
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
    # Step 2: Run each pure function separately
    # -------------------------------------------------------------------------
    ma_df = compute_moving_average_features(
        brick_df,
        fast_window=fast_window,
        slow_window=slow_window,
    )

    print_section_header("STEP 2 - PURE FUNCTION OUTPUT: MOVING AVERAGE FEATURES")
    print("This function returns only its own MA-related outputs.\n")
    print(
        ma_df.round(
            {
                "ma_fast": 2,
                "ma_slow": 2,
                "ma_spread": 2,
                "ma_fast_slope": 2,
            }
        ).to_string(index=False)
    )

    stoch_df = compute_stochastic_features(
        brick_df,
        k_window=k_window,
        d_window=d_window,
    )

    print_section_header("STEP 3 - PURE FUNCTION OUTPUT: STOCHASTIC FEATURES")
    print("This function returns only stochastic-related outputs.\n")
    print(
        stoch_df.round(
            {
                "stoch_k": 2,
                "stoch_d": 2,
            }
        ).to_string(index=False)
    )

    atr_df = compute_atr_features(
        brick_df,
        atr_window=atr_window,
    )

    print_section_header("STEP 4 - PURE FUNCTION OUTPUT: ATR FEATURES")
    print("This function returns only ATR-related outputs.\n")
    print(
        atr_df.round(
            {
                "true_range": 2,
                "atr": 2,
            }
        ).to_string(index=False)
    )

    trend_df = compute_trend_features(ma_df)

    print_section_header("STEP 5 - PURE FUNCTION OUTPUT: TREND FEATURES")
    print("This function depends explicitly on the moving average output block.\n")
    print(trend_df.to_string(index=False))

    momentum_df = compute_momentum_features(
        brick_df=brick_df,
        stoch_df=stoch_df,
        run_threshold=run_threshold,
    )

    print_section_header("STEP 6 - PURE FUNCTION OUTPUT: MOMENTUM FEATURES")
    print("This function depends explicitly on brick direction and stochastic outputs.\n")
    print(momentum_df.to_string(index=False))

    # -------------------------------------------------------------------------
    # Step 3: Assemble the full feature pack cleanly
    # -------------------------------------------------------------------------
    assembled_df = assemble_core_feature_pack(
        brick_df=brick_df,
        fast_window=fast_window,
        slow_window=slow_window,
        k_window=k_window,
        d_window=d_window,
        atr_window=atr_window,
        run_threshold=run_threshold,
    )

    print_section_header("STEP 7 - ASSEMBLED CORE FEATURE PACK")
    print("The final feature layer is now composed from the pure function outputs.\n")
    print(
        assembled_df[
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

    # -------------------------------------------------------------------------
    # Step 4: Prove the original input was not silently mutated
    # -------------------------------------------------------------------------
    input_unchanged = brick_df.equals(brick_df_before)

    print_section_header("STEP 8 - INPUT INTEGRITY CHECK")
    print("Did the pure feature functions silently mutate the original input dataframe?")
    print(f"\nInput unchanged: {input_unchanged}")

    if input_unchanged:
        print("Result: YES - the structural input remained intact.")
    else:
        print("Result: NO - something mutated the input unexpectedly.")

    print("\nOriginal input columns still present:")
    print(list(brick_df.columns))

    # -------------------------------------------------------------------------
    # Final takeaway
    # -------------------------------------------------------------------------
    print_section_header("LESSON 3 TAKEAWAY")
    print("The feature pack still provides the same analytical capability as Lesson 2.")
    print("But it is now built through cleaner architecture:")
    print("  - explicit inputs")
    print("  - explicit outputs")
    print("  - no hidden state")
    print("  - no silent input mutation")
    print("  - no strategy-specific hacks inside feature calculations")
    print("\nThis makes the feature layer easier to test, reuse, and assemble later.")


if __name__ == "__main__":
    main()