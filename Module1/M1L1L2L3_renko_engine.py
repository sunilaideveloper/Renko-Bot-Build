from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class RenkoConfig:
    brick_size: float
    reversal_bricks: int = 2
    confirmation_timeframe: str = "1-minute-close"
    price_column: str = "Close"
    require_bar_close_confirmation: bool = True


def _direction_label(value: int) -> str:
    if value == 1:
        return "UP"
    if value == -1:
        return "DOWN"
    return "NEUTRAL"


def build_renko_engine(
    minute_df: pd.DataFrame,
    config: RenkoConfig,
) -> pd.DataFrame:
    """
    Build confirmed internal Renko output from standardised minute data.

    Lesson 3 version:
    - uses the configured price column as the confirming close reference
    - timestamps each brick using the confirming bar timestamp
    - makes the course confirmation rule explicit in both logic and output
    """

    if minute_df is None or minute_df.empty:
        raise ValueError("minute_df is empty. The Renko engine needs standardised minute data.")

    required_columns = ["Open", "High", "Low", "Close"]
    missing = [col for col in required_columns if col not in minute_df.columns]
    if missing:
        raise ValueError(f"minute_df is missing required columns: {missing}")

    if config.brick_size <= 0:
        raise ValueError("brick_size must be greater than zero.")

    if config.reversal_bricks < 1:
        raise ValueError("reversal_bricks must be at least 1.")

    if config.price_column not in minute_df.columns:
        raise ValueError(f"price_column '{config.price_column}' not found in minute_df.")

    df = minute_df.copy()
    df.index = pd.to_datetime(df.index, utc=True, errors="coerce")
    df = df.sort_index()

    if df.index.isna().any():
        raise ValueError("minute_df contains invalid timestamps after datetime conversion.")

    if df.index.duplicated().any():
        raise ValueError("minute_df contains duplicate timestamps. Standardise input before building Renko.")

    renko_rows = []

    anchor = float(df.iloc[0][config.price_column])
    direction = 0
    brick_index = 0

    for ts, row in df.iterrows():
        confirming_price = float(row[config.price_column])

        if config.require_bar_close_confirmation is False:
            raise ValueError(
                "This course reference engine requires 1-minute close confirmation. "
                "Set require_bar_close_confirmation=True."
            )

        # -------------------------------------------------
        # Stage 1: neutral state, waiting for first direction
        # -------------------------------------------------
        if direction == 0:
            while confirming_price >= anchor + config.brick_size:
                brick_open = anchor
                brick_close = anchor + config.brick_size
                anchor = brick_close
                direction = 1
                brick_index += 1

                renko_rows.append(
                    {
                        "BrickTime": ts,
                        "BrickOpen": brick_open,
                        "BrickClose": brick_close,
                        "Direction": _direction_label(direction),
                        "BrickIndex": brick_index,
                        "SourceBarTime": ts,
                        "ConfirmedPrice": confirming_price,
                        "IsReversal": False,
                        "BrickSize": config.brick_size,
                        "ReversalBricks": config.reversal_bricks,
                        "ConfirmationMethod": config.confirmation_timeframe,
                        "BarCloseConfirmed": True,
                    }
                )

            while confirming_price <= anchor - config.brick_size:
                brick_open = anchor
                brick_close = anchor - config.brick_size
                anchor = brick_close
                direction = -1
                brick_index += 1

                renko_rows.append(
                    {
                        "BrickTime": ts,
                        "BrickOpen": brick_open,
                        "BrickClose": brick_close,
                        "Direction": _direction_label(direction),
                        "BrickIndex": brick_index,
                        "SourceBarTime": ts,
                        "ConfirmedPrice": confirming_price,
                        "IsReversal": False,
                        "BrickSize": config.brick_size,
                        "ReversalBricks": config.reversal_bricks,
                        "ConfirmationMethod": config.confirmation_timeframe,
                        "BarCloseConfirmed": True,
                    }
                )

        # -------------------------------------------------
        # Stage 2: current structure is UP
        # -------------------------------------------------
        elif direction == 1:
            while confirming_price >= anchor + config.brick_size:
                brick_open = anchor
                brick_close = anchor + config.brick_size
                anchor = brick_close
                brick_index += 1

                renko_rows.append(
                    {
                        "BrickTime": ts,
                        "BrickOpen": brick_open,
                        "BrickClose": brick_close,
                        "Direction": _direction_label(direction),
                        "BrickIndex": brick_index,
                        "SourceBarTime": ts,
                        "ConfirmedPrice": confirming_price,
                        "IsReversal": False,
                        "BrickSize": config.brick_size,
                        "ReversalBricks": config.reversal_bricks,
                        "ConfirmationMethod": config.confirmation_timeframe,
                        "BarCloseConfirmed": True,
                    }
                )

            if confirming_price <= anchor - (config.reversal_bricks * config.brick_size):
                direction = -1

                brick_open = anchor
                brick_close = anchor - config.brick_size
                anchor = brick_close
                brick_index += 1

                renko_rows.append(
                    {
                        "BrickTime": ts,
                        "BrickOpen": brick_open,
                        "BrickClose": brick_close,
                        "Direction": _direction_label(direction),
                        "BrickIndex": brick_index,
                        "SourceBarTime": ts,
                        "ConfirmedPrice": confirming_price,
                        "IsReversal": True,
                        "BrickSize": config.brick_size,
                        "ReversalBricks": config.reversal_bricks,
                        "ConfirmationMethod": config.confirmation_timeframe,
                        "BarCloseConfirmed": True,
                    }
                )

                while confirming_price <= anchor - config.brick_size:
                    brick_open = anchor
                    brick_close = anchor - config.brick_size
                    anchor = brick_close
                    brick_index += 1

                    renko_rows.append(
                        {
                            "BrickTime": ts,
                            "BrickOpen": brick_open,
                            "BrickClose": brick_close,
                            "Direction": _direction_label(direction),
                            "BrickIndex": brick_index,
                            "SourceBarTime": ts,
                            "ConfirmedPrice": confirming_price,
                            "IsReversal": False,
                            "BrickSize": config.brick_size,
                            "ReversalBricks": config.reversal_bricks,
                            "ConfirmationMethod": config.confirmation_timeframe,
                            "BarCloseConfirmed": True,
                        }
                    )

        # -------------------------------------------------
        # Stage 3: current structure is DOWN
        # -------------------------------------------------
        elif direction == -1:
            while confirming_price <= anchor - config.brick_size:
                brick_open = anchor
                brick_close = anchor - config.brick_size
                anchor = brick_close
                brick_index += 1

                renko_rows.append(
                    {
                        "BrickTime": ts,
                        "BrickOpen": brick_open,
                        "BrickClose": brick_close,
                        "Direction": _direction_label(direction),
                        "BrickIndex": brick_index,
                        "SourceBarTime": ts,
                        "ConfirmedPrice": confirming_price,
                        "IsReversal": False,
                        "BrickSize": config.brick_size,
                        "ReversalBricks": config.reversal_bricks,
                        "ConfirmationMethod": config.confirmation_timeframe,
                        "BarCloseConfirmed": True,
                    }
                )

            if confirming_price >= anchor + (config.reversal_bricks * config.brick_size):
                direction = 1

                brick_open = anchor
                brick_close = anchor + config.brick_size
                anchor = brick_close
                brick_index += 1

                renko_rows.append(
                    {
                        "BrickTime": ts,
                        "BrickOpen": brick_open,
                        "BrickClose": brick_close,
                        "Direction": _direction_label(direction),
                        "BrickIndex": brick_index,
                        "SourceBarTime": ts,
                        "ConfirmedPrice": confirming_price,
                        "IsReversal": True,
                        "BrickSize": config.brick_size,
                        "ReversalBricks": config.reversal_bricks,
                        "ConfirmationMethod": config.confirmation_timeframe,
                        "BarCloseConfirmed": True,
                    }
                )

                while confirming_price >= anchor + config.brick_size:
                    brick_open = anchor
                    brick_close = anchor + config.brick_size
                    anchor = brick_close
                    brick_index += 1

                    renko_rows.append(
                        {
                            "BrickTime": ts,
                            "BrickOpen": brick_open,
                            "BrickClose": brick_close,
                            "Direction": _direction_label(direction),
                            "BrickIndex": brick_index,
                            "SourceBarTime": ts,
                            "ConfirmedPrice": confirming_price,
                            "IsReversal": False,
                            "BrickSize": config.brick_size,
                            "ReversalBricks": config.reversal_bricks,
                            "ConfirmationMethod": config.confirmation_timeframe,
                            "BarCloseConfirmed": True,
                        }
                    )

    renko_df = pd.DataFrame(renko_rows)

    if not renko_df.empty:
        renko_df["BrickTime"] = pd.to_datetime(renko_df["BrickTime"], utc=True)
        renko_df["SourceBarTime"] = pd.to_datetime(renko_df["SourceBarTime"], utc=True)

    return renko_df


if __name__ == "__main__":
    sample_index = pd.date_range("2026-01-05 13:30:00", periods=6, freq="min", tz="UTC")
    sample_data = pd.DataFrame(
        {
            "Open": [100.0, 100.1, 101.3, 102.2, 101.2, 98.7],
            "High": [100.2, 101.4, 102.5, 102.4, 101.4, 99.8],
            "Low": [99.8, 100.0, 101.1, 100.9, 98.4, 98.2],
            "Close": [100.0, 101.2, 102.4, 101.0, 98.5, 99.6],
            "Volume": [1200, 1400, 1600, 1500, 2200, 1800],
        },
        index=sample_index,
    )

    config = RenkoConfig(
        brick_size=1.0,
        reversal_bricks=2,
        confirmation_timeframe="1-minute-close",
        price_column="Close",
        require_bar_close_confirmation=True,
    )

    renko_output = build_renko_engine(sample_data, config)

    print("Renko engine with 1-minute close confirmation completed.")
    print(f"Rows returned: {len(renko_output)}")
    print(renko_output)