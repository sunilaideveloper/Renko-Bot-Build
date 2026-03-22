from __future__ import annotations

"""
M5L2_fast_research_backtest.py

Lesson purpose:
- Build the first real fast research backtest path for Module 5
- Show how vectorised signal construction speeds up research
- Keep trade extraction explicit so students understand the plumbing
- Add rapid parameter testing without pretending this is the full truth
- Show where vectorbt and backtesting.py can help as optional library lanes

This lesson is the exploration engine.
It is NOT the full event-driven validator.
That comes in Lesson 3.
"""

from dataclasses import dataclass, asdict
from importlib.util import find_spec
from itertools import product
from typing import List, Dict, Any, Optional, Tuple

import numpy as np
import pandas as pd


# ============================================================
# SECTION 1 — BUILD A SMALL DEMO DATASET
# ============================================================

def build_demo_dataset() -> pd.DataFrame:
    """
    Build a small synthetic Renko-style close sequence for teaching.

    This is not meant to be a market data connector.
    It is a lesson dataset that lets students clearly see:
    - a rising trend
    - pullbacks
    - re-entries
    - parameter sensitivity

    We also create basic OHLC fields so the optional framework comparison
    sections have the format they expect.
    """
    closes = [
        100, 101, 102, 101, 103, 104, 103, 105, 106, 107,
        105, 104, 106, 108, 109, 107, 106, 108, 110, 111,
        109, 108, 110, 112, 113, 111, 110, 112, 114, 115
    ]

    timestamps = pd.date_range("2026-01-06 09:30:00", periods=len(closes), freq="5min")

    df = pd.DataFrame(
        {
            "timestamp": timestamps,
            "brick_id": range(1, len(closes) + 1),
            "close": closes,
        }
    )

    # Basic OHLC approximation so the data has a familiar market structure.
    df["open"] = df["close"].shift(1).fillna(df["close"])
    df["high"] = df[["open", "close"]].max(axis=1) + 0.25
    df["low"] = df[["open", "close"]].min(axis=1) - 0.25
    df["price_change"] = df["close"].diff().fillna(0)

    return df


# ============================================================
# SECTION 2 — BUILD FEATURES AND VECTORISED SIGNALS
# ============================================================

def add_feature_columns(
    df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    stoch_window: int = 5,
) -> pd.DataFrame:
    """
    Build a deliberately simple feature pack for the fast research lesson.

    This is not trying to replace Module 3.
    It is just enough feature structure to let the student see:
    - fast MA
    - slow MA
    - a simple stochastic-style momentum reading
    - feature-ready rows versus warm-up rows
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
    Build the signal state using vectorised logic.

    Fast research path philosophy:
    - the signal layer is calculated quickly
    - we use column logic rather than row-by-row object state
    - this is ideal for exploration and parameter sweeps
    - later, Lesson 3 will add slower stateful realism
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
# SECTION 3 — EXTRACT TRADES EXPLICITLY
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
    direction: str
    holding_bricks: int
    pnl_points: float
    notes: str


def extract_fast_research_trades(df: pd.DataFrame) -> List[Trade]:
    """
    Convert signal-state changes into completed trades.

    Important:
    Even though Lesson 2 uses vectorised signal construction,
    we STILL keep trade extraction explicit and readable.

    Why?
    Because students must understand:
    - where a trade actually begins
    - where it actually ends
    - how holding period is calculated
    - how P&L is formed

    Fast research assumptions for this lesson:
    - entry occurs on the same close where LONG first appears
    - exit occurs on the same close where LONG disappears
    - no fill lag
    - no slippage
    - no commission
    - one position at a time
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

        # Detect a new long entry.
        if not in_position and previous_signal != "LONG" and current_signal == "LONG":
            in_position = True
            entry_index = i
            entry_price = current_close

        # Detect a long exit.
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
                    direction="LONG",
                    holding_bricks=int(exit_index - entry_index),
                    pnl_points=round(exit_price - entry_price, 2),
                    notes="Fast research path: same-close entry/exit, no queue, no fill lag, no costs.",
                )
            )

            trade_id += 1
            in_position = False
            entry_index = None
            entry_price = None

    # Force close on the last row if a position is still open.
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
                direction="LONG",
                holding_bricks=int(exit_index - entry_index),
                pnl_points=round(exit_price - entry_price, 2),
                notes="Fast research path: forced final close on the last available row.",
            )
        )

    return trades


# ============================================================
# SECTION 4 — CALCULATE PRACTICAL PERFORMANCE METRICS
# ============================================================

def trades_to_frame(trades: List[Trade]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame(columns=list(Trade.__annotations__.keys()))
    return pd.DataFrame([asdict(t) for t in trades])


def build_equity_curve(trades: List[Trade]) -> pd.DataFrame:
    """
    Build a simple trade-by-trade equity curve.

    For Lesson 2 we do not need a massive analytics layer.
    We just need enough structure to support:
    - equity progression
    - peak equity
    - drawdown
    """
    if not trades:
        return pd.DataFrame(columns=["trade_id", "exit_time", "trade_pnl", "equity", "peak_equity", "drawdown"])

    pnl_values = [float(t.pnl_points) for t in trades]
    equity = np.cumsum(pnl_values)
    peak_equity = np.maximum.accumulate(equity)
    drawdown = equity - peak_equity

    return pd.DataFrame(
        {
            "trade_id": [t.trade_id for t in trades],
            "exit_time": [t.exit_time for t in trades],
            "trade_pnl": pnl_values,
            "equity": np.round(equity, 2),
            "peak_equity": np.round(peak_equity, 2),
            "drawdown": np.round(drawdown, 2),
        }
    )


def calculate_metrics(trades: List[Trade]) -> Dict[str, Any]:
    """
    Calculate a clean, practical metric set.

    We are deliberately avoiding vanity clutter here.
    Lesson 2 should teach the student to focus on useful research signals,
    not dashboard theatre.
    """
    if not trades:
        return {
            "total_trades": 0,
            "wins": 0,
            "losses": 0,
            "win_rate_pct": 0.0,
            "gross_profit": 0.0,
            "gross_loss": 0.0,
            "net_pnl_points": 0.0,
            "average_trade": 0.0,
            "average_winner": 0.0,
            "average_loser": 0.0,
            "profit_factor": 0.0,
            "expectancy": 0.0,
            "best_trade": 0.0,
            "worst_trade": 0.0,
            "max_drawdown": 0.0,
            "average_holding_bricks": 0.0,
        }

    pnl_values = [float(t.pnl_points) for t in trades]
    winners = [p for p in pnl_values if p > 0]
    losers = [p for p in pnl_values if p <= 0]

    gross_profit = float(round(sum(winners), 2))
    gross_loss = float(round(sum(losers), 2))
    gross_loss_abs = abs(gross_loss)

    equity_df = build_equity_curve(trades)
    profit_factor = float(round(gross_profit / gross_loss_abs, 2)) if gross_loss_abs > 0 else float("inf")
    max_drawdown = float(round(equity_df["drawdown"].min(), 2)) if not equity_df.empty else 0.0

    return {
        "total_trades": int(len(trades)),
        "wins": int(len(winners)),
        "losses": int(len(losers)),
        "win_rate_pct": float(round((len(winners) / len(trades)) * 100, 2)),
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "net_pnl_points": float(round(sum(pnl_values), 2)),
        "average_trade": float(round(np.mean(pnl_values), 2)),
        "average_winner": float(round(np.mean(winners), 2)) if winners else 0.0,
        "average_loser": float(round(np.mean(losers), 2)) if losers else 0.0,
        "profit_factor": profit_factor,
        "expectancy": float(round(np.mean(pnl_values), 2)),
        "best_trade": float(round(max(pnl_values), 2)),
        "worst_trade": float(round(min(pnl_values), 2)),
        "max_drawdown": max_drawdown,
        "average_holding_bricks": float(round(np.mean([t.holding_bricks for t in trades]), 2)),
    }


# ============================================================
# SECTION 5 — RUN THE REFERENCE FAST BACKTEST
# ============================================================

def run_reference_fast_backtest(
    df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    stoch_threshold: float,
) -> Tuple[pd.DataFrame, List[Trade], Dict[str, Any]]:
    """
    Run the transparent in-house fast research path.

    This is the protected reference engine for Lesson 2.
    """
    featured = add_feature_columns(
        df=df,
        fast_window=fast_window,
        slow_window=slow_window,
        stoch_window=5,
    )

    signalled = build_signal_state(
        df=featured,
        stoch_threshold=stoch_threshold,
    )

    trades = extract_fast_research_trades(signalled)
    metrics = calculate_metrics(trades)

    metrics.update(
        {
            "fast_window": int(fast_window),
            "slow_window": int(slow_window),
            "stoch_threshold": float(stoch_threshold),
        }
    )

    return signalled, trades, metrics


# ============================================================
# SECTION 6 — RUN A RAPID PARAMETER GRID
# ============================================================

def run_parameter_grid(df: pd.DataFrame, parameter_grid: Dict[str, List[Any]]) -> pd.DataFrame:
    """
    Sweep multiple parameter combinations quickly.

    This is where the fast research path earns its keep.
    We can screen multiple settings without pretending the result
    is a final live-grade truth.
    """
    rows: List[Dict[str, Any]] = []

    for fast_window, slow_window, stoch_threshold in product(
        parameter_grid["fast_window"],
        parameter_grid["slow_window"],
        parameter_grid["stoch_threshold"],
    ):
        # Keep the grid sane: fast MA should be faster than slow MA.
        if fast_window >= slow_window:
            continue

        _, trades, metrics = run_reference_fast_backtest(
            df=df,
            fast_window=int(fast_window),
            slow_window=int(slow_window),
            stoch_threshold=float(stoch_threshold),
        )

        rows.append(
            {
                "fast_window": int(fast_window),
                "slow_window": int(slow_window),
                "stoch_threshold": float(stoch_threshold),
                "total_trades": int(metrics["total_trades"]),
                "win_rate_pct": float(metrics["win_rate_pct"]),
                "net_pnl_points": float(metrics["net_pnl_points"]),
                "profit_factor": float(metrics["profit_factor"]) if metrics["profit_factor"] != float("inf") else float("inf"),
                "max_drawdown": float(metrics["max_drawdown"]),
                "average_trade": float(metrics["average_trade"]),
                "used_fast_reference_engine": True,
            }
        )

    if not rows:
        return pd.DataFrame()

    results = pd.DataFrame(rows)

    # A simple ranking score for lesson purposes.
    # This is NOT a production optimizer objective.
    results["score"] = (
        results["net_pnl_points"]
        + (results["profit_factor"].replace(np.inf, 10.0) * 0.5)
        + (results["win_rate_pct"] * 0.02)
        + results["max_drawdown"]
    )

    results = results.sort_values(["score", "net_pnl_points"], ascending=[False, False]).reset_index(drop=True)
    return results


# ============================================================
# SECTION 7 — OPTIONAL LIBRARY COMPARISON LANE
# ============================================================

def run_optional_vectorbt_comparison(signalled_df: pd.DataFrame) -> pd.DataFrame:
    """
    Optional vectorbt comparison.

    The lesson remains runnable without vectorbt.
    If the library is not installed, we simply report that and move on.
    """
    if find_spec("vectorbt") is None:
        return pd.DataFrame(
            [
                {
                    "library": "vectorbt",
                    "status": "SKIPPED",
                    "reason": "vectorbt is not installed in this environment.",
                }
            ]
        )

    try:
        import vectorbt as vbt

        entries = (
            (signalled_df["signal_state"].shift(1).fillna("FLAT") != "LONG")
            & (signalled_df["signal_state"] == "LONG")
        )
        exits = (
            (signalled_df["signal_state"].shift(1).fillna("FLAT") == "LONG")
            & (signalled_df["signal_state"] != "LONG")
        )

        portfolio = vbt.Portfolio.from_signals(
            close=signalled_df["close"],
            entries=entries,
            exits=exits,
            fees=0.0,
            slippage=0.0,
            direction="longonly",
        )

        return pd.DataFrame(
            [
                {
                    "library": "vectorbt",
                    "status": "RAN",
                    "total_return_pct": float(round(float(portfolio.total_return()) * 100, 2)),
                    "total_trades": int(portfolio.trades.count()),
                    "note": "Useful for fast research acceleration and wider parameter exploration.",
                }
            ]
        )

    except Exception as exc:
        return pd.DataFrame(
            [
                {
                    "library": "vectorbt",
                    "status": "FAILED",
                    "reason": str(exc),
                }
            ]
        )


def run_optional_backtesting_py_comparison(
    signalled_df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    stoch_threshold: float,
) -> pd.DataFrame:
    """
    Optional backtesting.py comparison.

    The key fix here is that backtesting.py Strategy subclasses must implement
    BOTH init() and next(). init() can be minimal, but it must exist.

    The lesson remains runnable even if the library is missing.
    """
    if find_spec("backtesting") is None:
        return pd.DataFrame(
            [
                {
                    "library": "backtesting.py",
                    "status": "SKIPPED",
                    "reason": "backtesting.py is not installed in this environment.",
                }
            ]
        )

    try:
        from backtesting import Backtest, Strategy

        bt_df = signalled_df[["open", "high", "low", "close"]].rename(
            columns={"open": "Open", "high": "High", "low": "Low", "close": "Close"}
        ).copy()

        # Keep the datetime index if available. backtesting.py accepts a datetime index.
        bt_df.index = pd.DatetimeIndex(signalled_df["timestamp"])

        class FrameworkSignalStrategy(Strategy):
            # Default parameter values. These are overwritten below before running.
            fast_window = 5
            slow_window = 7
            stoch_threshold = 65.0

            def init(self):
                """
                backtesting.py requires Strategy subclasses to implement init().
                We keep it minimal here because this Lesson 2 comparison is meant
                to stay simple and readable rather than fully indicator-driven.
                """
                pass

            def next(self):
                close_series = pd.Series(np.array(self.data.Close))
                i = len(close_series)

                # Wait until enough bars exist for the slow window and stochastic window.
                min_needed = max(int(self.slow_window), 5)
                if i < min_needed:
                    return

                fast_ma = close_series.rolling(int(self.fast_window)).mean().iloc[-1]
                slow_ma = close_series.rolling(int(self.slow_window)).mean().iloc[-1]

                window = close_series.iloc[-5:]
                low = float(window.min())
                high = float(window.max())

                stoch_k = 50.0 if high == low else ((float(close_series.iloc[-1]) - low) / (high - low)) * 100.0
                long_signal = (fast_ma > slow_ma) and (stoch_k >= float(self.stoch_threshold))

                if long_signal and not self.position:
                    self.buy()
                elif (not long_signal) and self.position:
                    self.position.close()

        # Inject the parameter values after class definition.
        FrameworkSignalStrategy.fast_window = int(fast_window)
        FrameworkSignalStrategy.slow_window = int(slow_window)
        FrameworkSignalStrategy.stoch_threshold = float(stoch_threshold)

        bt = Backtest(
            bt_df,
            FrameworkSignalStrategy,
            cash=10_000,
            commission=0.0,
            trade_on_close=True,
            exclusive_orders=True,
            finalize_trades=True,
        )

        stats = bt.run()

        return pd.DataFrame(
            [
                {
                    "library": "backtesting.py",
                    "status": "RAN",
                    "return_pct": float(round(float(stats["Return [%]"]), 2)) if "Return [%]" in stats else None,
                    "trades": int(stats["# Trades"]) if "# Trades" in stats else None,
                    "note": "Useful as a structured framework comparison for the fast research lane.",
                }
            ]
        )

    except Exception as exc:
        return pd.DataFrame(
            [
                {
                    "library": "backtesting.py",
                    "status": "FAILED",
                    "reason": str(exc),
                }
            ]
        )


# ============================================================
# SECTION 8 — PRESENT THE LESSON OUTPUT CLEANLY
# ============================================================

def print_heading(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def main() -> None:
    # Lesson reference configuration.
    reference_config = {
        "fast_window": 5,
        "slow_window": 7,
        "stoch_threshold": 65.0,
    }

    # Parameter grid for rapid exploration.
    parameter_grid = {
        "fast_window": [3, 4, 5],
        "slow_window": [6, 7, 8],
        "stoch_threshold": [55.0, 60.0, 65.0],
    }

    df = build_demo_dataset()

    signalled_df, trades, metrics = run_reference_fast_backtest(
        df=df,
        fast_window=reference_config["fast_window"],
        slow_window=reference_config["slow_window"],
        stoch_threshold=reference_config["stoch_threshold"],
    )

    trade_df = trades_to_frame(trades)
    equity_df = build_equity_curve(trades)
    grid_df = run_parameter_grid(df, parameter_grid)

    vectorbt_df = run_optional_vectorbt_comparison(signalled_df)
    backtesting_py_df = run_optional_backtesting_py_comparison(
        signalled_df=signalled_df,
        fast_window=reference_config["fast_window"],
        slow_window=reference_config["slow_window"],
        stoch_threshold=reference_config["stoch_threshold"],
    )

    print_heading("MODULE 5 LESSON 2 — BUILD THE FAST RESEARCH BACKTEST")
    print("This lesson builds the first real research engine used by the reference bot.")
    print("The job of this path is speed, exploration, screening, and rapid parameter testing.")
    print("It is useful, but it is not the final truth. Lesson 3 will add more realistic sequencing.")

    print_heading("REFERENCE CONFIG")
    print(pd.DataFrame([reference_config]).to_string(index=False))

    print_heading("DEMO INPUT DATASET")
    print(df.to_string(index=False))

    print_heading("FEATURES + SIGNAL STATE PREVIEW")
    preview_cols = [
        "timestamp",
        "brick_id",
        "close",
        "fast_ma",
        "slow_ma",
        "stoch_k",
        "feature_ready",
        "signal_state",
        "signal_change",
    ]
    print(signalled_df[preview_cols].to_string(index=False))

    print_heading("REFERENCE FAST RESEARCH TRADES")
    print(trade_df.to_string(index=False))

    print_heading("REFERENCE METRICS")
    print(pd.DataFrame([metrics]).to_string(index=False))

    print_heading("EQUITY CURVE VIEW")
    print(equity_df.to_string(index=False))

    print_heading("RAPID PARAMETER TESTING — TOP RESULTS")
    top_cols = [
        "fast_window",
        "slow_window",
        "stoch_threshold",
        "total_trades",
        "win_rate_pct",
        "net_pnl_points",
        "profit_factor",
        "max_drawdown",
        "average_trade",
        "score",
    ]
    print(grid_df[top_cols].head(10).to_string(index=False))

    print_heading("OPTIONAL LIBRARY COMPARISON — VECTORBT")
    print(vectorbt_df.to_string(index=False))

    print_heading("OPTIONAL LIBRARY COMPARISON — BACKTESTING.PY")
    print(backtesting_py_df.to_string(index=False))

    print_heading("LESSON 2 CONCLUSION")
    print("The fast research path helps us explore quickly.")
    print("It uses vectorised signal construction for speed.")
    print("It keeps trade extraction explicit so the logic stays auditable.")
    print("It gives us practical performance metrics and a rapid parameter grid.")
    print("It is useful for exploration, not a substitute for more realistic validation.")


if __name__ == "__main__":
    main()