from __future__ import annotations

import pandas as pd

from M1L1L2L3_renko_engine import RenkoConfig, build_renko_engine


def make_minute_df(close_values, start="2026-01-05 13:30:00"):
    index = pd.date_range(start, periods=len(close_values), freq="min", tz="UTC")
    return pd.DataFrame(
        {
            "Open": close_values,
            "High": close_values,
            "Low": close_values,
            "Close": close_values,
            "Volume": [1000] * len(close_values),
        },
        index=index,
    )


def run_test_case(name: str, close_values, brick_size=1.0, reversal_bricks=2):
    df = make_minute_df(close_values)
    config = RenkoConfig(
        brick_size=brick_size,
        reversal_bricks=reversal_bricks,
        confirmation_timeframe="1-minute-close",
        price_column="Close",
        require_bar_close_confirmation=True,
    )

    output = build_renko_engine(df, config)

    print("=" * 80)
    print(f"TEST CASE: {name}")
    print(f"Close values: {close_values}")
    print(f"Brick size: {brick_size} | Reversal bricks: {reversal_bricks}")
    print(f"Rows returned: {len(output)}")

    if output.empty:
        print("No bricks produced.")
    else:
        print(output[["BrickTime", "BrickOpen", "BrickClose", "Direction", "BrickIndex", "IsReversal"]])
    print()


if __name__ == "__main__":
    # 1. No-brick case
    run_test_case(
        name="No-brick case",
        close_values=[100.0, 100.2, 100.4, 100.6],
        brick_size=1.0,
        reversal_bricks=2,
    )

    # 2. One continuation brick
    run_test_case(
        name="One continuation brick",
        close_values=[100.0, 101.2],
        brick_size=1.0,
        reversal_bricks=2,
    )

    # 3. Multiple continuation bricks
    run_test_case(
        name="Multiple continuation bricks",
        close_values=[100.0, 103.4],
        brick_size=1.0,
        reversal_bricks=2,
    )

    # 4. One reversal case
    run_test_case(
        name="One reversal after initial rise",
        close_values=[100.0, 101.2, 102.1, 99.8],
        brick_size=1.0,
        reversal_bricks=2,
    )

    # 5. Large jump reversal
    run_test_case(
        name="Large jump reversal",
        close_values=[100.0, 102.2, 97.6],
        brick_size=1.0,
        reversal_bricks=2,
    )

    # 6. Threshold edge - exactly on threshold
    run_test_case(
        name="Exactly on threshold",
        close_values=[100.0, 101.0],
        brick_size=1.0,
        reversal_bricks=2,
    )

    # 7. Threshold edge - just below threshold
    run_test_case(
        name="Just below threshold",
        close_values=[100.0, 100.99],
        brick_size=1.0,
        reversal_bricks=2,
    )