from __future__ import annotations

"""
M5L5_optional_robustness_testing.py

Lesson purpose:
- Add an optional robustness layer after the core research path already works
- Demonstrate walk-forward concepts
- Evaluate parameter stability
- Review regime sensitivity
- Surface practical overfitting warnings
- Keep the lesson transparent and teachable rather than hiding everything in a framework

This is an extension lane for Module 5.
It is valuable, but it is not the minimum viable build path.
"""

from dataclasses import dataclass, asdict
from importlib.util import find_spec
from itertools import product
from typing import List, Dict, Any, Optional, Tuple

import numpy as np
import pandas as pd


# ============================================================
# SECTION 1 — BUILD A DEMO DATASET WITH SIMPLE REGIME LABELS
# ============================================================

def build_demo_dataset() -> pd.DataFrame:
    """
    Build a synthetic close sequence with rough regime zones.

    This is a teaching dataset, not a market data connector.
    The point is to create:
    - trending stretches
    - choppy stretches
    - pullback / recovery stretches
    so the robustness review has something meaningful to inspect.
    """
    closes = [
        # TREND_UP_1
        100, 101, 102, 103, 104, 105, 106, 105, 107, 108, 109, 110,
        # CHOP_1
        110, 109, 110, 108, 109, 107, 108, 109, 108, 110, 109, 108,
        # PULLBACK
        108, 107, 106, 105, 104, 103, 104, 103, 102, 101, 102, 103,
        # RECOVERY
        103, 104, 105, 106, 107, 108, 109, 108, 110, 111, 112, 113,
        # CHOP_2
        113, 112, 114, 113, 112, 114, 113, 115, 114, 113, 115, 114,
        # TREND_UP_2
        114, 115, 116, 117, 118, 119, 118, 120, 121, 122, 123, 124,
    ]

    timestamps = pd.date_range("2026-01-09 09:30:00", periods=len(closes), freq="5min")

    df = pd.DataFrame(
        {
            "timestamp": timestamps,
            "bar_index": range(len(closes)),
            "close": closes,
        }
    )

    df["open"] = df["close"].shift(1).fillna(df["close"])
    df["high"] = df[["open", "close"]].max(axis=1) + 0.25
    df["low"] = df[["open", "close"]].min(axis=1) - 0.25
    df["price_change"] = df["close"].diff().fillna(0)

    regime_labels = (
        ["TREND_UP_1"] * 12
        + ["CHOP_1"] * 12
        + ["PULLBACK"] * 12
        + ["RECOVERY"] * 12
        + ["CHOP_2"] * 12
        + ["TREND_UP_2"] * 12
    )
    df["regime"] = regime_labels

    return df


# ============================================================
# SECTION 2 — BUILD FEATURES AND A FAST RESEARCH SIGNAL
# ============================================================

def add_feature_columns(
    df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    stoch_window: int = 5,
) -> pd.DataFrame:
    """
    Build a compact feature layer for robustness work.

    We keep it simple:
    - fast MA
    - slow MA
    - stochastic-style momentum
    - feature readiness
    """
    out = df.copy()

    out["fast_ma"] = out["close"].rolling(fast_window, min_periods=fast_window).mean()
    out["slow_ma"] = out["close"].rolling(slow_window, min_periods=slow_window).mean()

    rolling_low = out["close"].rolling(stoch_window, min_periods=stoch_window).min()
    rolling_high = out["close"].rolling(stoch_window, min_periods=stoch_window).max()
    range_width = rolling_high - rolling_low

    out["stoch_k"] = np.where(
        range_width == 0,
        50.0,
        ((out["close"] - rolling_low) / range_width) * 100.0,
    )

    out["feature_ready"] = out[["fast_ma", "slow_ma", "stoch_k"]].notna().all(axis=1)
    return out


def build_signal_state(df: pd.DataFrame, stoch_threshold: float) -> pd.DataFrame:
    """
    Build a vectorised LONG / FLAT signal for the fast research path.
    """
    out = df.copy()

    long_mask = (
        out["feature_ready"]
        & (out["fast_ma"] > out["slow_ma"])
        & (out["stoch_k"] >= stoch_threshold)
    )

    out["signal_state"] = np.where(long_mask, "LONG", "FLAT")
    out["signal_change"] = out["signal_state"].ne(out["signal_state"].shift(1)).fillna(True)

    return out


# ============================================================
# SECTION 3 — EXTRACT FAST RESEARCH TRADES
# ============================================================

@dataclass
class Trade:
    trade_id: int
    entry_index: int
    exit_index: int
    entry_time: str
    exit_time: str
    entry_price: float
    exit_price: float
    entry_regime: str
    exit_regime: str
    holding_bars: int
    pnl_points: float
    notes: str


def extract_fast_research_trades(df: pd.DataFrame) -> List[Trade]:
    """
    Build a same-close fast-path trade log.

    This is enough for robustness work because the purpose of Lesson 5
    is not to rebuild the full event-driven engine.
    The purpose is to evaluate stability around the fast research layer.
    """
    trades: List[Trade] = []
    in_position = False
    entry_index: Optional[int] = None
    entry_price: Optional[float] = None
    trade_id = 1

    for i in range(len(df)):
        current_signal = df.loc[i, "signal_state"]
        previous_signal = df.loc[i - 1, "signal_state"] if i > 0 else "FLAT"
        current_close = float(df.loc[i, "close"])

        if not in_position and previous_signal != "LONG" and current_signal == "LONG":
            in_position = True
            entry_index = i
            entry_price = current_close

        elif in_position and previous_signal == "LONG" and current_signal != "LONG":
            exit_index = i
            exit_price = current_close

            trades.append(
                Trade(
                    trade_id=trade_id,
                    entry_index=int(entry_index),
                    exit_index=int(exit_index),
                    entry_time=str(df.loc[entry_index, "timestamp"]),
                    exit_time=str(df.loc[exit_index, "timestamp"]),
                    entry_price=float(entry_price),
                    exit_price=float(exit_price),
                    entry_regime=str(df.loc[entry_index, "regime"]),
                    exit_regime=str(df.loc[exit_index, "regime"]),
                    holding_bars=int(exit_index - entry_index),
                    pnl_points=round(exit_price - entry_price, 2),
                    notes="Fast robustness path: same-close entry/exit, no slippage, no commission.",
                )
            )
            trade_id += 1
            in_position = False
            entry_index = None
            entry_price = None

    if in_position and entry_index is not None and entry_price is not None:
        exit_index = len(df) - 1
        exit_price = float(df.loc[exit_index, "close"])

        trades.append(
            Trade(
                trade_id=trade_id,
                entry_index=int(entry_index),
                exit_index=int(exit_index),
                entry_time=str(df.loc[entry_index, "timestamp"]),
                exit_time=str(df.loc[exit_index, "timestamp"]),
                entry_price=float(entry_price),
                exit_price=float(exit_price),
                entry_regime=str(df.loc[entry_index, "regime"]),
                exit_regime=str(df.loc[exit_index, "regime"]),
                holding_bars=int(exit_index - entry_index),
                pnl_points=round(exit_price - entry_price, 2),
                notes="Fast robustness path: forced final close on the last row.",
            )
        )

    return trades


def trades_to_frame(trades: List[Trade]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame(columns=list(Trade.__annotations__.keys()))
    return pd.DataFrame([asdict(t) for t in trades])


def calculate_trade_metrics(trades: List[Trade]) -> Dict[str, Any]:
    """
    Build a compact metric set used inside robustness analysis.

    The point here is not huge reporting.
    The point is enough consistency to compare runs across windows.
    """
    if not trades:
        return {
            "total_trades": 0,
            "wins": 0,
            "losses": 0,
            "win_rate_pct": 0.0,
            "net_pnl_points": 0.0,
            "average_trade": 0.0,
            "profit_factor": 0.0,
            "best_trade": 0.0,
            "worst_trade": 0.0,
        }

    pnl_values = [float(t.pnl_points) for t in trades]
    winners = [p for p in pnl_values if p > 0]
    losers = [p for p in pnl_values if p <= 0]

    gross_profit = float(round(sum(winners), 2))
    gross_loss = float(round(sum(losers), 2))
    profit_factor = round(gross_profit / abs(gross_loss), 2) if gross_loss != 0 else np.inf

    return {
        "total_trades": int(len(trades)),
        "wins": int(len(winners)),
        "losses": int(len(losers)),
        "win_rate_pct": round((len(winners) / len(trades)) * 100, 2),
        "net_pnl_points": round(sum(pnl_values), 2),
        "average_trade": round(float(np.mean(pnl_values)), 2),
        "profit_factor": profit_factor,
        "best_trade": round(max(pnl_values), 2),
        "worst_trade": round(min(pnl_values), 2),
    }


def run_fast_backtest(
    df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    stoch_threshold: float,
) -> Tuple[pd.DataFrame, List[Trade], Dict[str, Any]]:
    """
    Run one fast research configuration.
    """
    signalled = add_feature_columns(df, fast_window=fast_window, slow_window=slow_window, stoch_window=5)
    signalled = build_signal_state(signalled, stoch_threshold=stoch_threshold)
    trades = extract_fast_research_trades(signalled)
    metrics = calculate_trade_metrics(trades)

    metrics.update(
        {
            "fast_window": int(fast_window),
            "slow_window": int(slow_window),
            "stoch_threshold": float(stoch_threshold),
        }
    )
    return signalled, trades, metrics


# ============================================================
# SECTION 4 — BUILD WALK-FORWARD SPLITS
# ============================================================

@dataclass
class RobustnessConfig:
    fast_windows: Tuple[int, ...] = (3, 4, 5)
    slow_windows: Tuple[int, ...] = (6, 7, 8)
    stoch_thresholds: Tuple[float, ...] = (55.0, 60.0, 65.0)
    train_size: int = 24
    test_size: int = 12
    step_size: int = 12


def build_walk_forward_splits(
    df: pd.DataFrame,
    train_size: int,
    test_size: int,
    step_size: int,
) -> pd.DataFrame:
    """
    Build rolling train / test windows.

    Example:
    - train on bars 0 to 23
    - test on bars 24 to 35
    - move forward by step_size
    """
    rows: List[Dict[str, Any]] = []
    split_id = 1

    start = 0
    while start + train_size + test_size <= len(df):
        train_start = start
        train_end = start + train_size - 1
        test_start = train_end + 1
        test_end = test_start + test_size - 1

        rows.append(
            {
                "split_id": split_id,
                "train_start": train_start,
                "train_end": train_end,
                "test_start": test_start,
                "test_end": test_end,
                "train_start_time": str(df.loc[train_start, "timestamp"]),
                "train_end_time": str(df.loc[train_end, "timestamp"]),
                "test_start_time": str(df.loc[test_start, "timestamp"]),
                "test_end_time": str(df.loc[test_end, "timestamp"]),
            }
        )

        split_id += 1
        start += step_size

    return pd.DataFrame(rows)


# ============================================================
# SECTION 5 — RUN WALK-FORWARD ROBUSTNESS TESTS
# ============================================================

def run_walk_forward_grid(
    df: pd.DataFrame,
    config: RobustnessConfig,
    splits_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Evaluate a grid of parameter sets across multiple walk-forward windows.

    This produces the raw material for:
    - train vs test comparison
    - stability analysis
    - overfitting warnings
    """
    rows: List[Dict[str, Any]] = []

    for fast_window, slow_window, stoch_threshold in product(
        config.fast_windows,
        config.slow_windows,
        config.stoch_thresholds,
    ):
        if fast_window >= slow_window:
            continue

        for _, split in splits_df.iterrows():
            train_df = df.iloc[int(split["train_start"]): int(split["train_end"]) + 1].copy().reset_index(drop=True)
            test_df = df.iloc[int(split["test_start"]): int(split["test_end"]) + 1].copy().reset_index(drop=True)

            _, train_trades, train_metrics = run_fast_backtest(
                train_df,
                fast_window=int(fast_window),
                slow_window=int(slow_window),
                stoch_threshold=float(stoch_threshold),
            )
            _, test_trades, test_metrics = run_fast_backtest(
                test_df,
                fast_window=int(fast_window),
                slow_window=int(slow_window),
                stoch_threshold=float(stoch_threshold),
            )

            rows.append(
                {
                    "split_id": int(split["split_id"]),
                    "fast_window": int(fast_window),
                    "slow_window": int(slow_window),
                    "stoch_threshold": float(stoch_threshold),
                    "train_trades": int(train_metrics["total_trades"]),
                    "train_net_pnl": float(train_metrics["net_pnl_points"]),
                    "train_win_rate_pct": float(train_metrics["win_rate_pct"]),
                    "test_trades": int(test_metrics["total_trades"]),
                    "test_net_pnl": float(test_metrics["net_pnl_points"]),
                    "test_win_rate_pct": float(test_metrics["win_rate_pct"]),
                    "train_test_decay": round(float(test_metrics["net_pnl_points"]) - float(train_metrics["net_pnl_points"]), 2),
                    "test_positive": float(test_metrics["net_pnl_points"]) > 0,
                }
            )

    return pd.DataFrame(rows)


# ============================================================
# SECTION 6 — MEASURE PARAMETER STABILITY
# ============================================================

def build_parameter_stability_table(wf_df: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregate walk-forward results by parameter set.

    This is the main stability table for the lesson.
    """
    if wf_df.empty:
        return pd.DataFrame()

    grouped = (
        wf_df.groupby(["fast_window", "slow_window", "stoch_threshold"], as_index=False)
        .agg(
            splits=("split_id", "count"),
            avg_train_net_pnl=("train_net_pnl", "mean"),
            avg_test_net_pnl=("test_net_pnl", "mean"),
            std_test_net_pnl=("test_net_pnl", "std"),
            avg_train_win_rate=("train_win_rate_pct", "mean"),
            avg_test_win_rate=("test_win_rate_pct", "mean"),
            positive_test_splits=("test_positive", "sum"),
            avg_decay=("train_test_decay", "mean"),
        )
    )

    grouped["test_pass_rate_pct"] = ((grouped["positive_test_splits"] / grouped["splits"]) * 100).round(2)
    grouped["avg_train_net_pnl"] = grouped["avg_train_net_pnl"].round(2)
    grouped["avg_test_net_pnl"] = grouped["avg_test_net_pnl"].round(2)
    grouped["std_test_net_pnl"] = grouped["std_test_net_pnl"].fillna(0.0).round(2)
    grouped["avg_train_win_rate"] = grouped["avg_train_win_rate"].round(2)
    grouped["avg_test_win_rate"] = grouped["avg_test_win_rate"].round(2)
    grouped["avg_decay"] = grouped["avg_decay"].round(2)

    # A simple lesson-level robustness score.
    grouped["robustness_score"] = (
        grouped["avg_test_net_pnl"]
        + (grouped["test_pass_rate_pct"] * 0.03)
        - grouped["std_test_net_pnl"]
        + (grouped["avg_test_win_rate"] * 0.01)
    ).round(2)

    grouped = grouped.sort_values(
        ["robustness_score", "avg_test_net_pnl", "test_pass_rate_pct"],
        ascending=[False, False, False],
    ).reset_index(drop=True)

    return grouped


def calculate_neighbourhood_support(stability_df: pd.DataFrame) -> pd.DataFrame:
    """
    Check whether top parameter sets have support from nearby neighbours.

    This is a simple practical test:
    if the best parameter set is isolated and the nearby configurations are poor,
    that is a warning sign.
    """
    if stability_df.empty:
        return pd.DataFrame()

    rows: List[Dict[str, Any]] = []

    parameter_rows = stability_df.to_dict("records")

    for row in parameter_rows:
        fw = int(row["fast_window"])
        sw = int(row["slow_window"])
        th = float(row["stoch_threshold"])

        neighbours = []
        for candidate in parameter_rows:
            c_fw = int(candidate["fast_window"])
            c_sw = int(candidate["slow_window"])
            c_th = float(candidate["stoch_threshold"])

            fast_near = abs(c_fw - fw) <= 1
            slow_near = abs(c_sw - sw) <= 1
            th_near = abs(c_th - th) <= 5.0

            if fast_near and slow_near and th_near:
                neighbours.append(candidate["avg_test_net_pnl"])

        rows.append(
            {
                "fast_window": fw,
                "slow_window": sw,
                "stoch_threshold": th,
                "neighbour_count": len(neighbours),
                "neighbour_avg_test_net_pnl": round(float(np.mean(neighbours)), 2) if neighbours else 0.0,
                "neighbour_min_test_net_pnl": round(float(np.min(neighbours)), 2) if neighbours else 0.0,
                "neighbour_max_test_net_pnl": round(float(np.max(neighbours)), 2) if neighbours else 0.0,
            }
        )

    return pd.DataFrame(rows)


# ============================================================
# SECTION 7 — REVIEW REGIME SENSITIVITY
# ============================================================

def build_regime_sensitivity_summary(
    df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    stoch_threshold: float,
) -> pd.DataFrame:
    """
    Run one configuration and summarise trade outcomes by entry regime.

    This is not trying to build a perfect regime engine.
    It is simply showing whether the system's behaviour is narrow or broad.
    """
    _, trades, _ = run_fast_backtest(
        df=df,
        fast_window=fast_window,
        slow_window=slow_window,
        stoch_threshold=stoch_threshold,
    )
    trade_df = trades_to_frame(trades)

    if trade_df.empty:
        return pd.DataFrame()

    grouped = (
        trade_df.groupby("entry_regime", as_index=False)
        .agg(
            trades=("trade_id", "count"),
            total_net_pnl=("pnl_points", "sum"),
            average_trade=("pnl_points", "mean"),
            average_hold=("holding_bars", "mean"),
        )
    )
    grouped["total_net_pnl"] = grouped["total_net_pnl"].round(2)
    grouped["average_trade"] = grouped["average_trade"].round(2)
    grouped["average_hold"] = grouped["average_hold"].round(2)
    grouped = grouped.sort_values(["total_net_pnl", "trades"], ascending=[False, False]).reset_index(drop=True)
    return grouped


# ============================================================
# SECTION 8 — SURFACE PRACTICAL OVERFITTING WARNINGS
# ============================================================

def build_overfitting_warning_table(
    stability_df: pd.DataFrame,
    neighbourhood_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Convert robustness signals into practical warnings.

    This is intentionally human-readable.
    The lesson is about suspicion in the right places, not false certainty.
    """
    if stability_df.empty or neighbourhood_df.empty:
        return pd.DataFrame()

    merged = stability_df.merge(
        neighbourhood_df,
        on=["fast_window", "slow_window", "stoch_threshold"],
        how="left",
    )

    warnings_rows: List[Dict[str, Any]] = []

    for _, row in merged.iterrows():
        warning_flags = []

        if row["avg_train_net_pnl"] > 0 and row["avg_test_net_pnl"] <= 0:
            warning_flags.append("Train positive but test non-positive.")

        if row["avg_decay"] < -1.5:
            warning_flags.append("Noticeable train-to-test deterioration.")

        if row["test_pass_rate_pct"] < 50:
            warning_flags.append("Low proportion of positive test windows.")

        if row["std_test_net_pnl"] > 2.5:
            warning_flags.append("Test-window behaviour is unstable.")

        if row["neighbour_avg_test_net_pnl"] < row["avg_test_net_pnl"] * 0.4:
            warning_flags.append("Top setting appears weakly supported by neighbours.")

        if row["avg_test_net_pnl"] > 0 and row["avg_test_win_rate"] < 40:
            warning_flags.append("Positive test result may depend on a narrow trade distribution.")

        if not warning_flags:
            warning_flags.append("No major warning flags from this simple robustness scan.")

        warnings_rows.append(
            {
                "fast_window": int(row["fast_window"]),
                "slow_window": int(row["slow_window"]),
                "stoch_threshold": float(row["stoch_threshold"]),
                "warning_summary": " | ".join(warning_flags),
            }
        )

    return pd.DataFrame(warnings_rows)


def build_robustness_verdict(
    top_stability_df: pd.DataFrame,
    warning_df: pd.DataFrame,
    regime_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Create a readable operator verdict.

    The verdict is designed to say:
    - what looks respectable
    - what looks fragile
    - what should be done next
    """
    if top_stability_df.empty:
        return pd.DataFrame(
            [
                {
                    "verdict_area": "SUMMARY",
                    "message": "No robustness verdict available because the stability table is empty.",
                }
            ]
        )

    best = top_stability_df.iloc[0]
    best_warning = warning_df[
        (warning_df["fast_window"] == best["fast_window"])
        & (warning_df["slow_window"] == best["slow_window"])
        & (warning_df["stoch_threshold"] == best["stoch_threshold"])
    ]

    best_warning_text = (
        best_warning["warning_summary"].iloc[0]
        if not best_warning.empty
        else "No warning summary available."
    )

    regime_comment = "Regime sensitivity not available."
    if not regime_df.empty:
        best_regime = regime_df.iloc[0]["entry_regime"]
        regime_comment = f"Best contributing entry regime in this sample: {best_regime}."

    rows = [
        {
            "verdict_area": "BEST_CANDIDATE",
            "message": (
                f"Top robustness candidate = fast={int(best['fast_window'])}, "
                f"slow={int(best['slow_window'])}, stoch={float(best['stoch_threshold'])}. "
                f"Average test net P&L = {best['avg_test_net_pnl']}, "
                f"test pass rate = {best['test_pass_rate_pct']}%."
            ),
        },
        {
            "verdict_area": "WARNING_SCAN",
            "message": best_warning_text,
        },
        {
            "verdict_area": "REGIME_NOTE",
            "message": regime_comment,
        },
        {
            "verdict_area": "NEXT_STEP",
            "message": (
                "Carry only the more stable-looking candidates into further validation. "
                "Do not trust a top score blindly if neighbouring support is weak or test decay is heavy."
            ),
        },
    ]

    return pd.DataFrame(rows)


# ============================================================
# SECTION 9 — OPTIONAL LIBRARY CONTEXT
# ============================================================

def get_vectorbt_status() -> pd.DataFrame:
    """
    Keep the lesson runnable even if vectorbt is not installed.
    """
    return pd.DataFrame(
        [
            {
                "library": "vectorbt",
                "installed": find_spec("vectorbt") is not None,
                "lesson_5_role": "Optional acceleration for larger parameter sweeps and broader robustness scans.",
                "course_rule": "Understand the internal walk-forward and stability logic first, then use libraries to scale it.",
            }
        ]
    )


# ============================================================
# SECTION 10 — PRESENT THE LESSON OUTPUT CLEANLY
# ============================================================

def print_heading(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def main() -> None:
    config = RobustnessConfig()

    df = build_demo_dataset()

    splits_df = build_walk_forward_splits(
        df=df,
        train_size=config.train_size,
        test_size=config.test_size,
        step_size=config.step_size,
    )

    wf_df = run_walk_forward_grid(
        df=df,
        config=config,
        splits_df=splits_df,
    )

    stability_df = build_parameter_stability_table(wf_df)
    neighbourhood_df = calculate_neighbourhood_support(stability_df)
    warning_df = build_overfitting_warning_table(stability_df, neighbourhood_df)

    # Use the best stability candidate for the regime review.
    if not stability_df.empty:
        best = stability_df.iloc[0]
        regime_df = build_regime_sensitivity_summary(
            df=df,
            fast_window=int(best["fast_window"]),
            slow_window=int(best["slow_window"]),
            stoch_threshold=float(best["stoch_threshold"]),
        )
    else:
        regime_df = pd.DataFrame()

    verdict_df = build_robustness_verdict(
        top_stability_df=stability_df.head(5),
        warning_df=warning_df,
        regime_df=regime_df,
    )

    vectorbt_status_df = get_vectorbt_status()

    print_heading("MODULE 5 LESSON 5 — ADD OPTIONAL ROBUSTNESS TESTING")
    print("This lesson adds a robustness layer after the core research path is already working.")
    print("The goal is not to find a magical parameter set.")
    print("The goal is to identify whether the apparent edge looks stable or flattering.")

    print_heading("ROBUSTNESS CONFIG")
    print(pd.DataFrame([asdict(config)]).to_string(index=False))

    print_heading("DEMO DATASET WITH REGIME PREVIEW")
    preview_cols = ["timestamp", "bar_index", "close", "price_change", "regime"]
    print(df[preview_cols].to_string(index=False))

    print_heading("PARAMETER GRID USED IN THIS LESSON")
    parameter_grid_df = pd.DataFrame(
        {
            "fast_window": [config.fast_windows],
            "slow_window": [config.slow_windows],
            "stoch_thresholds": [config.stoch_thresholds],
        }
    )
    print(parameter_grid_df.to_string(index=False))

    print_heading("WALK-FORWARD SPLIT SUMMARY")
    print(splits_df.to_string(index=False))

    print_heading("RAW WALK-FORWARD RESULTS")
    print(wf_df.to_string(index=False))

    print_heading("PARAMETER STABILITY TABLE")
    print(stability_df.to_string(index=False))

    print_heading("NEIGHBOURHOOD STABILITY CHECK")
    print(neighbourhood_df.to_string(index=False))

    print_heading("REGIME SENSITIVITY SUMMARY FOR BEST ROBUSTNESS CANDIDATE")
    print(regime_df.to_string(index=False))

    print_heading("OVERFITTING WARNING TABLE")
    print(warning_df.to_string(index=False))

    print_heading("READABLE ROBUSTNESS VERDICT")
    print(verdict_df.to_string(index=False))

    print_heading("OPTIONAL LIBRARY CONTEXT — VECTORBT")
    print(vectorbt_status_df.to_string(index=False))

    print_heading("LESSON 5 CONCLUSION")
    print("A good backtest result is not enough on its own.")
    print("Walk-forward analysis helps expose window dependence.")
    print("Parameter stability helps expose isolated, fragile settings.")
    print("Regime sensitivity helps expose narrow market dependence.")
    print("Overfitting warnings help the system builder become suspicious in the right places.")
    print("That is why robustness work belongs after the core research path is already functioning.")


if __name__ == "__main__":
    main()