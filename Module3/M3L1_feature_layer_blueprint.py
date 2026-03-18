"""
M3L1_feature_layer_blueprint.py

Lesson purpose
--------------
This file is the Lesson 1 blueprint for Module 3.

We are NOT building the full production feature layer yet.
Instead, we are making the architecture visible.

We want students to see the difference between:
1. confirmed Renko bricks
2. derived analytical features
3. placeholder signal logic

Why this matters
----------------
A clean bot build should not jump straight from "a brick formed"
to "buy now" or "sell now".

There should be a proper analytical layer in the middle.

This script demonstrates that separation clearly with:
- a small confirmed Renko-style dataset
- a few simple derived features
- a deliberately separate placeholder signal column
"""

from __future__ import annotations

import pandas as pd
import numpy as np


def build_sample_confirmed_bricks() -> pd.DataFrame:
    """
    Create a small confirmed Renko-style dataset.

    In the real project, this would come from:
    - Module 2 data layer
    - Module 1 Renko engine

    For Lesson 1, we embed a tiny sample directly in the file so the student
    can run one script and see the feature-layer story clearly.
    """
    data = [
        # timestamp, brick_close, brick_direction, brick_index
        ("2026-03-01 09:30:00", 100.0,  1, 1),
        ("2026-03-01 09:31:00", 101.0,  1, 2),
        ("2026-03-01 09:32:00", 102.0,  1, 3),
        ("2026-03-01 09:33:00", 101.0, -1, 4),
        ("2026-03-01 09:34:00", 100.0, -1, 5),
        ("2026-03-01 09:35:00", 101.0,  1, 6),
        ("2026-03-01 09:36:00", 102.0,  1, 7),
        ("2026-03-01 09:37:00", 103.0,  1, 8),
        ("2026-03-01 09:38:00", 102.0, -1, 9),
        ("2026-03-01 09:39:00", 103.0,  1, 10),
        ("2026-03-01 09:40:00", 104.0,  1, 11),
        ("2026-03-01 09:41:00", 105.0,  1, 12),
    ]

    df = pd.DataFrame(
        data,
        columns=["timestamp", "brick_close", "brick_direction", "brick_index"]
    )

    df["timestamp"] = pd.to_datetime(df["timestamp"])

    # Add a simple label so the raw brick layer is easier to read on screen.
    df["brick_label"] = np.where(df["brick_direction"] == 1, "UP", "DOWN")

    return df


def calculate_run_length(direction_series: pd.Series) -> pd.Series:
    """
    Calculate consecutive run length of brick direction.

    Example:
    directions = [1, 1, 1, -1, -1, 1]
    run_length = [1, 2, 3, 1, 2, 1]

    This is a nice Lesson 1 example because it shows how a raw structural field
    can be turned into a more meaningful momentum-style feature.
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


def add_blueprint_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add a SMALL number of features for Lesson 1.

    Important:
    We are not building the full feature pack yet.
    This is just enough to demonstrate how confirmed bricks become
    reusable analytical context.

    Features added here:
    - ma_fast: short moving average on brick closes
    - ma_slow: slower moving average on brick closes
    - trend_bias: fast MA above/below slow MA
    - direction_run_length: consecutive brick direction count
    - momentum_state: simple human-readable momentum description
    """
    out = df.copy()

    # Simple moving averages on the confirmed brick close.
    # In Lesson 2 we will expand and formalise the feature pack.
    out["ma_fast"] = out["brick_close"].rolling(window=3, min_periods=1).mean()
    out["ma_slow"] = out["brick_close"].rolling(window=5, min_periods=1).mean()

    # Trend bias is a clean example of a reusable derived feature.
    # We are not creating a trade here. We are just describing state.
    out["trend_bias"] = np.where(
        out["ma_fast"] > out["ma_slow"],
        "BULLISH",
        np.where(out["ma_fast"] < out["ma_slow"], "BEARISH", "NEUTRAL")
    )

    # Count how many bricks in a row have moved in the same direction.
    out["direction_run_length"] = calculate_run_length(out["brick_direction"])

    # Convert structural persistence into a more readable momentum-style label.
    out["momentum_state"] = np.select(
        [
            (out["brick_direction"] == 1) & (out["direction_run_length"] >= 2),
            (out["brick_direction"] == -1) & (out["direction_run_length"] >= 2),
        ],
        [
            "UP_MOMENTUM_BUILDING",
            "DOWN_MOMENTUM_BUILDING",
        ],
        default="TRANSITIONAL"
    )

    return out


def add_placeholder_signal_layer(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add a deliberately simple placeholder signal.

    Important teaching point:
    The signal comes AFTER the features.

    We are not saying this is the final strategy logic.
    We are only showing how a strategy layer would CONSUME features.

    Placeholder rule:
    - long_watch if trend is bullish and upward momentum is building
    - short_watch if trend is bearish and downward momentum is building
    - otherwise neutral
    """
    out = df.copy()

    long_condition = (
        (out["trend_bias"] == "BULLISH") &
        (out["momentum_state"] == "UP_MOMENTUM_BUILDING")
    )

    short_condition = (
        (out["trend_bias"] == "BEARISH") &
        (out["momentum_state"] == "DOWN_MOMENTUM_BUILDING")
    )

    out["signal_placeholder"] = np.select(
        [long_condition, short_condition],
        ["LONG_WATCH", "SHORT_WATCH"],
        default="NO_ACTION"
    )

    return out


def print_section_header(title: str) -> None:
    """Pretty print a section heading so the terminal output tells a clearer story."""
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def main() -> None:
    """
    Run the Lesson 1 blueprint demonstration.

    The output is intentionally broken into 3 stages:
    1. raw confirmed brick view
    2. feature-enriched view
    3. strategy-facing view with placeholder signal

    This helps the student SEE the architecture separation.
    """
    # ---------------------------------------------------------------------
    # STEP 1: Build a small confirmed Renko-style brick stream
    # ---------------------------------------------------------------------
    bricks_df = build_sample_confirmed_bricks()

    print_section_header("STEP 1 - CONFIRMED BRICK LAYER")
    print("These columns describe structure only. No analytical interpretation yet.\n")
    print(
        bricks_df[
            ["timestamp", "brick_index", "brick_close", "brick_direction", "brick_label"]
        ].to_string(index=False)
    )

    # ---------------------------------------------------------------------
    # STEP 2: Add features
    # ---------------------------------------------------------------------
    feature_df = add_blueprint_features(bricks_df)

    print_section_header("STEP 2 - FEATURE LAYER")
    print("Now the confirmed bricks have been enriched with analytical context.\n")
    print(
        feature_df[
            [
                "timestamp",
                "brick_close",
                "brick_label",
                "ma_fast",
                "ma_slow",
                "trend_bias",
                "direction_run_length",
                "momentum_state",
            ]
        ]
        .round({"ma_fast": 2, "ma_slow": 2})
        .to_string(index=False)
    )

    # ---------------------------------------------------------------------
    # STEP 3: Add a placeholder signal layer
    # ---------------------------------------------------------------------
    strategy_df = add_placeholder_signal_layer(feature_df)

    print_section_header("STEP 3 - SIGNAL LAYER (PLACEHOLDER ONLY)")
    print("The signal is generated AFTER the features, not mixed into them.\n")
    print(
        strategy_df[
            [
                "timestamp",
                "brick_close",
                "trend_bias",
                "momentum_state",
                "signal_placeholder",
            ]
        ].to_string(index=False)
    )

    # ---------------------------------------------------------------------
    # STEP 4: Final summary
    # ---------------------------------------------------------------------
    print_section_header("LESSON 1 TAKEAWAY")
    print("Bricks describe structure.")
    print("Features describe analytical state.")
    print("Signals consume features to make decisions.")
    print("\nThat separation is the architectural purpose of Module 3.")


if __name__ == "__main__":
    main()