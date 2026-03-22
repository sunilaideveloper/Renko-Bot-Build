from __future__ import annotations

"""
M5L6_optional_distribution_thinking.py

Lesson purpose:
- Add optional distribution thinking to Module 5
- Show why one realised backtest path is not the whole truth
- Demonstrate shuffled trade-order paths
- Demonstrate bootstrap resampled paths
- Compare terminal P&L, drawdown, and losing streak variation
- Keep the lesson transparent and teachable rather than hiding the logic

This is an optional extension layer.
It improves judgment, but it is not part of the minimum viable build.
"""

from dataclasses import dataclass, asdict
from typing import List, Dict, Any, Optional, Tuple

import numpy as np
import pandas as pd


# ============================================================
# SECTION 1 — BUILD A SMALL DEMO DATASET
# ============================================================

def build_demo_dataset() -> pd.DataFrame:
    """
    Build a synthetic price series for the distribution lesson.

    We want a sequence that generates:
    - multiple trades
    - both wins and losses
    - enough variation to make path-order effects visible
    """
    closes = [
        100, 101, 102, 103, 101, 100, 102, 104, 105, 103,
        102, 104, 106, 107, 105, 104, 106, 108, 109, 107,
        106, 105, 107, 109, 111, 110, 108, 107, 109, 111,
        112, 110, 109, 111, 113, 114, 112, 111, 113, 115,
        116, 114, 113, 115, 117, 118, 116, 115, 117, 119
    ]

    timestamps = pd.date_range("2026-01-10 09:30:00", periods=len(closes), freq="5min")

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
    return df


# ============================================================
# SECTION 2 — BUILD A COMPACT FAST RESEARCH PATH
# ============================================================

def add_feature_columns(
    df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    stoch_window: int = 5,
) -> pd.DataFrame:
    """
    Build a simple feature layer for the lesson.

    We keep it compact because the lesson is about path variation,
    not feature engineering.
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
    Build a vectorised LONG / FLAT signal state.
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


@dataclass
class Trade:
    trade_id: int
    entry_index: int
    exit_index: int
    entry_time: str
    exit_time: str
    entry_price: float
    exit_price: float
    holding_bars: int
    pnl_points: float
    notes: str


def extract_fast_research_trades(df: pd.DataFrame) -> List[Trade]:
    """
    Build same-close trades from the signal state.

    This is enough for Lesson 6 because the purpose is to analyse
    path variation in the resulting trade outcomes.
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
                    holding_bars=int(exit_index - entry_index),
                    pnl_points=round(exit_price - entry_price, 2),
                    notes="Fast distribution path: same-close entry/exit, no slippage, no commission.",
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
                holding_bars=int(exit_index - entry_index),
                pnl_points=round(exit_price - entry_price, 2),
                notes="Fast distribution path: forced final close on the last row.",
            )
        )

    return trades


def trades_to_frame(trades: List[Trade]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame(columns=list(Trade.__annotations__.keys()))
    return pd.DataFrame([asdict(t) for t in trades])


# ============================================================
# SECTION 3 — BUILD THE ORIGINAL REALISED PATH VIEW
# ============================================================

def longest_losing_streak(pnl_values: List[float]) -> int:
    """
    Measure the longest run of non-positive trades.
    """
    max_streak = 0
    current_streak = 0

    for pnl in pnl_values:
        if pnl <= 0:
            current_streak += 1
            max_streak = max(max_streak, current_streak)
        else:
            current_streak = 0

    return max_streak


def build_path_statistics(pnl_values: List[float], path_label: str, path_id: int) -> Dict[str, Any]:
    """
    Convert one sequence of trade P&L values into a compact path summary.
    """
    pnl_array = np.array(pnl_values, dtype=float)

    if len(pnl_array) == 0:
        return {
            "path_label": path_label,
            "path_id": path_id,
            "trade_count": 0,
            "terminal_pnl": 0.0,
            "average_trade": 0.0,
            "best_trade": 0.0,
            "worst_trade": 0.0,
            "max_drawdown": 0.0,
            "longest_losing_streak": 0,
        }

    equity = np.cumsum(pnl_array)
    peak = np.maximum.accumulate(equity)
    drawdown = equity - peak

    return {
        "path_label": path_label,
        "path_id": path_id,
        "trade_count": int(len(pnl_array)),
        "terminal_pnl": round(float(equity[-1]), 2),
        "average_trade": round(float(np.mean(pnl_array)), 2),
        "best_trade": round(float(np.max(pnl_array)), 2),
        "worst_trade": round(float(np.min(pnl_array)), 2),
        "max_drawdown": round(float(np.min(drawdown)), 2),
        "longest_losing_streak": int(longest_losing_streak(pnl_array.tolist())),
    }


def build_original_path_df(trades: List[Trade]) -> pd.DataFrame:
    """
    Build the realised path summary from the original backtest order.
    """
    pnl_values = [float(t.pnl_points) for t in trades]
    return pd.DataFrame([build_path_statistics(pnl_values, path_label="ORIGINAL_PATH", path_id=0)])


# ============================================================
# SECTION 4 — RUN SHUFFLED AND BOOTSTRAP PATH SIMULATIONS
# ============================================================

@dataclass
class DistributionConfig:
    fast_window: int = 5
    slow_window: int = 7
    stoch_threshold: float = 60.0
    shuffle_runs: int = 300
    bootstrap_runs: int = 300
    random_seed: int = 42


def run_shuffled_path_simulations(pnl_values: List[float], runs: int, rng: np.random.Generator) -> pd.DataFrame:
    """
    Generate alternative paths by shuffling the order of the same trade set.

    This isolates the effect of trade ordering while preserving the same outcomes.
    """
    rows: List[Dict[str, Any]] = []

    for path_id in range(1, runs + 1):
        shuffled = rng.permutation(pnl_values)
        rows.append(build_path_statistics(shuffled.tolist(), path_label="SHUFFLED_PATH", path_id=path_id))

    return pd.DataFrame(rows)


def run_bootstrap_path_simulations(pnl_values: List[float], runs: int, rng: np.random.Generator) -> pd.DataFrame:
    """
    Generate alternative paths by resampling trades with replacement.

    This creates a broader range of possible path outcomes than pure shuffling.
    """
    rows: List[Dict[str, Any]] = []
    trade_count = len(pnl_values)

    for path_id in range(1, runs + 1):
        sampled = rng.choice(pnl_values, size=trade_count, replace=True)
        rows.append(build_path_statistics(sampled.tolist(), path_label="BOOTSTRAP_PATH", path_id=path_id))

    return pd.DataFrame(rows)


# ============================================================
# SECTION 5 — BUILD DISTRIBUTION SUMMARIES
# ============================================================

def build_percentile_summary(sim_df: pd.DataFrame, path_label: str) -> pd.DataFrame:
    """
    Build percentile summaries for terminal P&L, drawdown, and losing streaks.
    """
    subset = sim_df[sim_df["path_label"] == path_label].copy()
    if subset.empty:
        return pd.DataFrame()

    summary_rows = []

    for metric in ["terminal_pnl", "max_drawdown", "longest_losing_streak"]:
        values = subset[metric].astype(float).values

        summary_rows.append(
            {
                "path_label": path_label,
                "metric": metric,
                "min": round(float(np.min(values)), 2),
                "p05": round(float(np.percentile(values, 5)), 2),
                "p25": round(float(np.percentile(values, 25)), 2),
                "median": round(float(np.percentile(values, 50)), 2),
                "p75": round(float(np.percentile(values, 75)), 2),
                "p95": round(float(np.percentile(values, 95)), 2),
                "max": round(float(np.max(values)), 2),
            }
        )

    return pd.DataFrame(summary_rows)


def build_worst_path_examples(sim_df: pd.DataFrame, top_n: int = 5) -> pd.DataFrame:
    """
    Show the roughest paths by drawdown and by terminal result.

    This keeps the lesson grounded in practical worst-case awareness.
    """
    if sim_df.empty:
        return pd.DataFrame()

    out = sim_df.copy()
    out = out.sort_values(["max_drawdown", "terminal_pnl"], ascending=[True, True]).reset_index(drop=True)
    return out.head(top_n)


def build_distribution_verdict(
    original_df: pd.DataFrame,
    shuffled_df: pd.DataFrame,
    bootstrap_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Produce a readable operator verdict.

    The goal is to summarise:
    - how the original path compares with the simulation range
    - whether drawdown risk is meaningfully larger under alternative paths
    - why the learner should care
    """
    rows: List[Dict[str, Any]] = []

    original = original_df.iloc[0]

    shuffled_dd_p05 = float(np.percentile(shuffled_df["max_drawdown"], 5)) if not shuffled_df.empty else 0.0
    bootstrap_dd_p05 = float(np.percentile(bootstrap_df["max_drawdown"], 5)) if not bootstrap_df.empty else 0.0
    shuffled_term_p05 = float(np.percentile(shuffled_df["terminal_pnl"], 5)) if not shuffled_df.empty else 0.0
    bootstrap_term_p05 = float(np.percentile(bootstrap_df["terminal_pnl"], 5)) if not bootstrap_df.empty else 0.0

    dd_warning = (
        "Alternative paths show materially worse drawdown than the original realised path."
        if (shuffled_dd_p05 < original["max_drawdown"]) or (bootstrap_dd_p05 < original["max_drawdown"])
        else "Alternative path drawdown is not materially worse than the original path in this small simulation."
    )

    terminal_warning = (
        "Alternative path terminal outcomes include weaker results than the original realised path."
        if (shuffled_term_p05 < original["terminal_pnl"]) or (bootstrap_term_p05 < original["terminal_pnl"])
        else "Alternative terminal outcomes are not meaningfully worse than the original path in this small simulation."
    )

    rows.append(
        {
            "verdict_area": "ORIGINAL_PATH",
            "message": (
                f"Original path terminal P&L = {original['terminal_pnl']}, "
                f"max drawdown = {original['max_drawdown']}, "
                f"longest losing streak = {original['longest_losing_streak']}."
            ),
        }
    )
    rows.append(
        {
            "verdict_area": "DRAWDOWN_WARNING",
            "message": dd_warning,
        }
    )
    rows.append(
        {
            "verdict_area": "TERMINAL_WARNING",
            "message": terminal_warning,
        }
    )
    rows.append(
        {
            "verdict_area": "NEXT_STEP",
            "message": (
                "Use distribution thinking to stress-test emotional and capital survivability. "
                "Do not treat one pleasant equity curve as the whole story."
            ),
        }
    )

    return pd.DataFrame(rows)


# ============================================================
# SECTION 6 — PRESENT THE LESSON OUTPUT CLEANLY
# ============================================================

def print_heading(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def main() -> None:
    config = DistributionConfig()
    rng = np.random.default_rng(config.random_seed)

    df = build_demo_dataset()

    signalled = add_feature_columns(
        df=df,
        fast_window=config.fast_window,
        slow_window=config.slow_window,
        stoch_window=5,
    )
    signalled = build_signal_state(signalled, config.stoch_threshold)

    trades = extract_fast_research_trades(signalled)
    trade_df = trades_to_frame(trades)

    pnl_values = trade_df["pnl_points"].astype(float).tolist() if not trade_df.empty else []

    original_path_df = build_original_path_df(trades)
    shuffled_df = run_shuffled_path_simulations(pnl_values, runs=config.shuffle_runs, rng=rng)
    bootstrap_df = run_bootstrap_path_simulations(pnl_values, runs=config.bootstrap_runs, rng=rng)

    shuffled_percentiles_df = build_percentile_summary(shuffled_df, "SHUFFLED_PATH")
    bootstrap_percentiles_df = build_percentile_summary(bootstrap_df, "BOOTSTRAP_PATH")
    percentile_df = pd.concat([shuffled_percentiles_df, bootstrap_percentiles_df], ignore_index=True)

    worst_shuffled_df = build_worst_path_examples(shuffled_df, top_n=5)
    worst_bootstrap_df = build_worst_path_examples(bootstrap_df, top_n=5)
    verdict_df = build_distribution_verdict(original_path_df, shuffled_df, bootstrap_df)

    print_heading("MODULE 5 LESSON 6 — ADD OPTIONAL DISTRIBUTION THINKING")
    print("This lesson adds path variation awareness to the research layer.")
    print("The point is not to replace the backtest.")
    print("The point is to stop treating one realised equity curve as the whole truth.")

    print_heading("DISTRIBUTION CONFIG")
    print(pd.DataFrame([asdict(config)]).to_string(index=False))

    print_heading("DEMO DATASET")
    print(df.to_string(index=False))

    print_heading("ORIGINAL REALISED TRADE LOG")
    print(trade_df.to_string(index=False))

    print_heading("ORIGINAL PATH SUMMARY")
    print(original_path_df.to_string(index=False))

    print_heading("SHUFFLED PATH SIMULATION SUMMARY")
    print(shuffled_df.head(15).to_string(index=False))

    print_heading("BOOTSTRAP PATH SIMULATION SUMMARY")
    print(bootstrap_df.head(15).to_string(index=False))

    print_heading("PERCENTILE SUMMARY TABLE")
    print(percentile_df.to_string(index=False))

    print_heading("WORST SHUFFLED PATH EXAMPLES")
    print(worst_shuffled_df.to_string(index=False))

    print_heading("WORST BOOTSTRAP PATH EXAMPLES")
    print(worst_bootstrap_df.to_string(index=False))

    print_heading("READABLE DISTRIBUTION VERDICT")
    print(verdict_df.to_string(index=False))

    print_heading("LESSON 6 CONCLUSION")
    print("One realised path is not the whole story.")
    print("Shuffled paths show what sequence alone can do to drawdown and streaks.")
    print("Bootstrap paths show a wider range of possible outcome paths.")
    print("Distribution thinking improves path awareness, not prediction.")
    print("That is why this lesson is useful, but still sits in the optional extension lane.")
    

if __name__ == "__main__":
    main()