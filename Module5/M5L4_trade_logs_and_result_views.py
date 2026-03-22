from __future__ import annotations

"""
M5L4_trade_logs_and_result_views.py

Lesson purpose:
- Standardise trade logs and event logs into a clean review format
- Build practical result metrics from those logs
- Show equity, drawdown, and streak views clearly
- Produce grouped summaries and a readable operator verdict
- Keep the review layer useful rather than bloated with vanity metrics

This lesson is about reviewing research output properly.
It is not another strategy lesson and it is not another full backtest-engine lesson.
"""

from dataclasses import dataclass, asdict
from importlib.util import find_spec
from typing import List, Dict, Any, Optional, Tuple

import numpy as np
import pandas as pd


# ============================================================
# SECTION 1 — BUILD A SMALL DEMO DATASET
# ============================================================

def build_demo_dataset() -> pd.DataFrame:
    """
    Build a controlled synthetic price sequence for the result-review lesson.

    We want enough movement to generate:
    - a few trades
    - both positive and negative outcomes
    - visible drawdown and streak behaviour
    """
    closes = [
        100, 101, 102, 101, 103, 104, 103, 105, 106, 107,
        105, 104, 106, 108, 109, 107, 106, 108, 110, 111,
        109, 108, 110, 112, 113, 111, 110, 112, 114, 115,
        113, 112, 111, 113, 114, 112, 111, 110, 112, 113
    ]

    timestamps = pd.date_range("2026-01-08 09:30:00", periods=len(closes), freq="5min")

    df = pd.DataFrame(
        {
            "timestamp": timestamps,
            "brick_id": range(1, len(closes) + 1),
            "close": closes,
        }
    )

    df["open"] = df["close"].shift(1).fillna(df["close"])
    df["high"] = df[["open", "close"]].max(axis=1) + 0.25
    df["low"] = df[["open", "close"]].min(axis=1) - 0.25
    df["price_change"] = df["close"].diff().fillna(0)

    return df


# ============================================================
# SECTION 2 — BUILD A SIMPLE SIGNAL STATE
# ============================================================

def add_feature_columns(
    df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    stoch_window: int = 5,
) -> pd.DataFrame:
    """
    Build a compact feature layer for the review demo.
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

    The review lesson is not focused on signal design, so the signal logic
    stays deliberately simple and stable.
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
# SECTION 3 — BUILD FAST-PATH RESEARCH TRADES
# ============================================================

@dataclass
class FastTrade:
    trade_id: int
    path_type: str
    direction: str
    entry_index: int
    exit_index: int
    entry_time: str
    exit_time: str
    entry_price: float
    exit_price: float
    holding_bricks: int
    gross_pnl_points: float
    net_pnl_points: float
    entry_reason: str
    exit_reason: str
    notes: str


def extract_fast_trades(df: pd.DataFrame) -> List[FastTrade]:
    """
    Build a same-close fast-path trade log.

    This gives us a clean reference log for comparison with the event-driven path.
    """
    trades: List[FastTrade] = []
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
            gross = round(exit_price - entry_price, 2)

            trades.append(
                FastTrade(
                    trade_id=trade_id,
                    path_type="FAST_RESEARCH",
                    direction="LONG",
                    entry_index=int(entry_index),
                    exit_index=int(exit_index),
                    entry_time=str(df.loc[entry_index, "timestamp"]),
                    exit_time=str(df.loc[exit_index, "timestamp"]),
                    entry_price=float(entry_price),
                    exit_price=float(exit_price),
                    holding_bricks=int(exit_index - entry_index),
                    gross_pnl_points=gross,
                    net_pnl_points=gross,
                    entry_reason="Signal turned LONG under fast same-close path.",
                    exit_reason="Signal left LONG under fast same-close path.",
                    notes="Fast review path: same-close entry/exit, no slippage, no commission.",
                )
            )

            trade_id += 1
            in_position = False
            entry_index = None
            entry_price = None

    if in_position and entry_index is not None and entry_price is not None:
        exit_index = len(df) - 1
        exit_price = float(df.loc[exit_index, "close"])
        gross = round(exit_price - entry_price, 2)

        trades.append(
            FastTrade(
                trade_id=trade_id,
                path_type="FAST_RESEARCH",
                direction="LONG",
                entry_index=int(entry_index),
                exit_index=int(exit_index),
                entry_time=str(df.loc[entry_index, "timestamp"]),
                exit_time=str(df.loc[exit_index, "timestamp"]),
                entry_price=float(entry_price),
                exit_price=float(exit_price),
                holding_bricks=int(exit_index - entry_index),
                gross_pnl_points=gross,
                net_pnl_points=gross,
                entry_reason="Signal turned LONG under fast same-close path.",
                exit_reason="Forced final close on last row.",
                notes="Fast review path: forced final close at end of sample.",
            )
        )

    return trades


# ============================================================
# SECTION 4 — BUILD EVENT-DRIVEN LOGS AND TRADES
# ============================================================

@dataclass
class ReviewConfig:
    fast_window: int = 5
    slow_window: int = 7
    stoch_threshold: float = 65.0
    stoch_window: int = 5
    quantity: float = 1.0
    slippage_points: float = 0.25
    commission_per_side: float = 0.10
    entry_fill_delay_bars: int = 1
    exit_fill_delay_bars: int = 1
    force_close_last_bar: bool = True


@dataclass
class EventRecord:
    event_id: int
    path_type: str
    bar_index: int
    timestamp: str
    stage: str
    action: str
    state_before: str
    state_after: str
    details: str


@dataclass
class OrderRecord:
    order_id: int
    path_type: str
    side: str
    submit_index: int
    submit_time: str
    requested_price: float
    planned_fill_index: int
    planned_fill_time: str
    status: str
    filled_index: Optional[int]
    filled_time: Optional[str]
    filled_price: Optional[float]
    notes: str


@dataclass
class EventTrade:
    trade_id: int
    path_type: str
    direction: str
    entry_order_id: int
    exit_order_id: int
    entry_index: int
    exit_index: int
    entry_time: str
    exit_time: str
    entry_price: float
    exit_price: float
    holding_bricks: int
    gross_pnl_points: float
    net_pnl_points: float
    entry_reason: str
    exit_reason: str
    notes: str


def run_event_driven_path(
    df: pd.DataFrame,
    config: ReviewConfig,
) -> Tuple[pd.DataFrame, List[EventRecord], List[OrderRecord], List[EventTrade]]:
    """
    Run a compact event-driven review path so Lesson 4 has realistic logs to review.

    This is not the full Lesson 3 file copied line-for-line.
    It is a review-friendly version that still produces:
    - event log
    - order blotter
    - closed trade log
    """
    signalled = add_feature_columns(
        df=df,
        fast_window=config.fast_window,
        slow_window=config.slow_window,
        stoch_window=config.stoch_window,
    )
    signalled = build_signal_state(signalled, config.stoch_threshold)

    events: List[EventRecord] = []
    orders: List[OrderRecord] = []
    trades: List[EventTrade] = []

    event_id = 1
    order_id = 1
    trade_id = 1

    state = "FLAT"
    open_position: Optional[Dict[str, Any]] = None

    def log_event(
        bar_index: int,
        stage: str,
        action: str,
        state_before: str,
        state_after: str,
        details: str,
    ) -> None:
        nonlocal event_id
        events.append(
            EventRecord(
                event_id=event_id,
                path_type="EVENT_DRIVEN",
                bar_index=int(bar_index),
                timestamp=str(signalled.loc[bar_index, "timestamp"]),
                stage=stage,
                action=action,
                state_before=state_before,
                state_after=state_after,
                details=details,
            )
        )
        event_id += 1

    for i in range(len(signalled)):
        current_time = str(signalled.loc[i, "timestamp"])
        current_close = float(signalled.loc[i, "close"])
        current_signal = signalled.loc[i, "signal_state"]
        previous_signal = signalled.loc[i - 1, "signal_state"] if i > 0 else "FLAT"

        # Process fills first.
        due_orders = [o for o in orders if o.status == "QUEUED" and o.planned_fill_index == i]

        for order in due_orders:
            before = state

            if order.side == "BUY":
                fill_price = round(current_close + config.slippage_points, 2)
                order.status = "FILLED"
                order.filled_index = i
                order.filled_time = current_time
                order.filled_price = fill_price

                open_position = {
                    "entry_order_id": order.order_id,
                    "entry_index": i,
                    "entry_time": current_time,
                    "entry_price": fill_price,
                    "entry_reason": order.notes,
                }
                state = "LONG"

                log_event(
                    bar_index=i,
                    stage="FILL",
                    action="ENTRY_FILLED",
                    state_before=before,
                    state_after=state,
                    details=f"Entry filled at {fill_price}.",
                )

            elif order.side == "SELL":
                fill_price = round(current_close - config.slippage_points, 2)
                order.status = "FILLED"
                order.filled_index = i
                order.filled_time = current_time
                order.filled_price = fill_price

                if open_position is not None:
                    gross_pnl = round(fill_price - open_position["entry_price"], 2)
                    total_cost = round(config.commission_per_side * 2, 2)
                    net_pnl = round(gross_pnl - total_cost, 2)

                    trades.append(
                        EventTrade(
                            trade_id=trade_id,
                            path_type="EVENT_DRIVEN",
                            direction="LONG",
                            entry_order_id=int(open_position["entry_order_id"]),
                            exit_order_id=int(order.order_id),
                            entry_index=int(open_position["entry_index"]),
                            exit_index=i,
                            entry_time=str(open_position["entry_time"]),
                            exit_time=current_time,
                            entry_price=float(open_position["entry_price"]),
                            exit_price=fill_price,
                            holding_bricks=int(i - open_position["entry_index"]),
                            gross_pnl_points=gross_pnl,
                            net_pnl_points=net_pnl,
                            entry_reason=str(open_position["entry_reason"]),
                            exit_reason=order.notes,
                            notes="Event-driven review path: queued order, delayed fill, slippage, commission.",
                        )
                    )
                    trade_id += 1

                open_position = None
                state = "FLAT"

                log_event(
                    bar_index=i,
                    stage="FILL",
                    action="EXIT_FILLED",
                    state_before=before,
                    state_after=state,
                    details=f"Exit filled at {fill_price}.",
                )

        # Detect signal changes.
        signal_action: Optional[str] = None
        if previous_signal != "LONG" and current_signal == "LONG":
            signal_action = "ENTER_LONG"
        elif previous_signal == "LONG" and current_signal != "LONG":
            signal_action = "EXIT_LONG"

        if signal_action is not None:
            log_event(
                bar_index=i,
                stage="SIGNAL",
                action=signal_action,
                state_before=state,
                state_after=state,
                details=f"Signal changed from {previous_signal} to {current_signal}.",
            )

            approved = False
            approval_reason = ""

            if signal_action == "ENTER_LONG" and state == "FLAT":
                approved = True
                approval_reason = "Entry approved by review-time gate."
            elif signal_action == "EXIT_LONG" and state == "LONG":
                approved = True
                approval_reason = "Exit approved by review-time gate."
            else:
                approval_reason = "Action blocked because current position state did not allow it."

            log_event(
                bar_index=i,
                stage="RISK",
                action="APPROVED" if approved else "BLOCKED",
                state_before=state,
                state_after=state,
                details=approval_reason,
            )

            if approved:
                if signal_action == "ENTER_LONG":
                    side = "BUY"
                    fill_index = min(i + config.entry_fill_delay_bars, len(signalled) - 1)
                else:
                    side = "SELL"
                    fill_index = min(i + config.exit_fill_delay_bars, len(signalled) - 1)

                orders.append(
                    OrderRecord(
                        order_id=order_id,
                        path_type="EVENT_DRIVEN",
                        side=side,
                        submit_index=i,
                        submit_time=current_time,
                        requested_price=current_close,
                        planned_fill_index=fill_index,
                        planned_fill_time=str(signalled.loc[fill_index, "timestamp"]),
                        status="QUEUED",
                        filled_index=None,
                        filled_time=None,
                        filled_price=None,
                        notes=f"{signal_action} queued for later fill.",
                    )
                )

                log_event(
                    bar_index=i,
                    stage="ORDER",
                    action="ORDER_QUEUED",
                    state_before=state,
                    state_after=state,
                    details=f"Order {order_id} queued as {side} for later fill.",
                )

                order_id += 1

    # Force close if still open.
    if config.force_close_last_bar and open_position is not None:
        last_index = len(signalled) - 1
        last_time = str(signalled.loc[last_index, "timestamp"])
        last_close = float(signalled.loc[last_index, "close"])
        fill_price = round(last_close - config.slippage_points, 2)

        gross_pnl = round(fill_price - open_position["entry_price"], 2)
        total_cost = round(config.commission_per_side * 2, 2)
        net_pnl = round(gross_pnl - total_cost, 2)

        forced_order_id = order_id
        orders.append(
            OrderRecord(
                order_id=forced_order_id,
                path_type="EVENT_DRIVEN",
                side="SELL",
                submit_index=last_index,
                submit_time=last_time,
                requested_price=last_close,
                planned_fill_index=last_index,
                planned_fill_time=last_time,
                status="FILLED",
                filled_index=last_index,
                filled_time=last_time,
                filled_price=fill_price,
                notes="Forced final close because the dataset ended with an open position.",
            )
        )

        trades.append(
            EventTrade(
                trade_id=trade_id,
                path_type="EVENT_DRIVEN",
                direction="LONG",
                entry_order_id=int(open_position["entry_order_id"]),
                exit_order_id=int(forced_order_id),
                entry_index=int(open_position["entry_index"]),
                exit_index=last_index,
                entry_time=str(open_position["entry_time"]),
                exit_time=last_time,
                entry_price=float(open_position["entry_price"]),
                exit_price=fill_price,
                holding_bricks=int(last_index - open_position["entry_index"]),
                gross_pnl_points=gross_pnl,
                net_pnl_points=net_pnl,
                entry_reason=str(open_position["entry_reason"]),
                exit_reason="Forced final close",
                notes="Event-driven review path: force-closed at end of data.",
            )
        )

        log_event(
            bar_index=last_index,
            stage="FORCE_CLOSE",
            action="FORCED_EXIT",
            state_before="LONG",
            state_after="FLAT",
            details=f"Position force-closed at {fill_price}.",
        )

    return signalled, events, orders, trades


# ============================================================
# SECTION 5 — STANDARDISE REVIEW TABLES
# ============================================================

def fast_trades_to_frame(trades: List[FastTrade]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame(columns=list(FastTrade.__annotations__.keys()))
    return pd.DataFrame([asdict(t) for t in trades])


def events_to_frame(events: List[EventRecord]) -> pd.DataFrame:
    if not events:
        return pd.DataFrame(columns=list(EventRecord.__annotations__.keys()))
    return pd.DataFrame([asdict(e) for e in events])


def orders_to_frame(orders: List[OrderRecord]) -> pd.DataFrame:
    if not orders:
        return pd.DataFrame(columns=list(OrderRecord.__annotations__.keys()))
    return pd.DataFrame([asdict(o) for o in orders])


def event_trades_to_frame(trades: List[EventTrade]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame(columns=list(EventTrade.__annotations__.keys()))
    return pd.DataFrame([asdict(t) for t in trades])


def build_standard_trade_review_table(
    fast_trade_df: pd.DataFrame,
    event_trade_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Standardise both trade paths into one review-friendly schema.

    This is the core of the lesson:
    clean structure first, then clean review.
    """
    review_columns = [
        "path_type",
        "trade_id",
        "direction",
        "entry_time",
        "exit_time",
        "entry_price",
        "exit_price",
        "holding_bricks",
        "gross_pnl_points",
        "net_pnl_points",
        "entry_reason",
        "exit_reason",
        "notes",
    ]

    fast_review = fast_trade_df.copy()
    if not fast_review.empty:
        fast_review = fast_review[review_columns]

    event_review = event_trade_df.copy()
    if not event_review.empty:
        event_review = event_review[review_columns]

    combined = pd.concat([fast_review, event_review], ignore_index=True)
    return combined.sort_values(["path_type", "trade_id"]).reset_index(drop=True)


# ============================================================
# SECTION 6 — CALCULATE RESULT METRICS AND RISK VIEWS
# ============================================================

def build_equity_curve(trade_df: pd.DataFrame, path_type: str) -> pd.DataFrame:
    subset = trade_df[trade_df["path_type"] == path_type].copy().reset_index(drop=True)
    if subset.empty:
        return pd.DataFrame(
            columns=[
                "path_type",
                "trade_id",
                "exit_time",
                "trade_net_pnl",
                "equity",
                "peak_equity",
                "drawdown",
                "drawdown_duration",
            ]
        )

    pnl = subset["net_pnl_points"].astype(float).values
    equity = np.cumsum(pnl)
    peak = np.maximum.accumulate(equity)
    drawdown = equity - peak

    durations = []
    current_duration = 0
    for dd in drawdown:
        if dd < 0:
            current_duration += 1
        else:
            current_duration = 0
        durations.append(current_duration)

    return pd.DataFrame(
        {
            "path_type": path_type,
            "trade_id": subset["trade_id"].values,
            "exit_time": subset["exit_time"].values,
            "trade_net_pnl": np.round(pnl, 2),
            "equity": np.round(equity, 2),
            "peak_equity": np.round(peak, 2),
            "drawdown": np.round(drawdown, 2),
            "drawdown_duration": durations,
        }
    )


def longest_losing_streak(pnl_values: List[float]) -> int:
    max_streak = 0
    current_streak = 0

    for pnl in pnl_values:
        if pnl <= 0:
            current_streak += 1
            max_streak = max(max_streak, current_streak)
        else:
            current_streak = 0

    return max_streak


def calculate_metrics_by_path(trade_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []

    for path_type in sorted(trade_df["path_type"].unique()):
        subset = trade_df[trade_df["path_type"] == path_type].copy()
        pnl_values = subset["net_pnl_points"].astype(float).tolist()
        winners = [p for p in pnl_values if p > 0]
        losers = [p for p in pnl_values if p <= 0]

        equity_df = build_equity_curve(trade_df, path_type)
        max_dd = float(equity_df["drawdown"].min()) if not equity_df.empty else 0.0
        max_dd_duration = int(equity_df["drawdown_duration"].max()) if not equity_df.empty else 0

        gross_profit = round(sum(winners), 2)
        gross_loss = round(sum(losers), 2)
        profit_factor = round(gross_profit / abs(gross_loss), 2) if gross_loss != 0 else np.inf

        rows.append(
            {
                "path_type": path_type,
                "total_trades": int(len(subset)),
                "wins": int(len(winners)),
                "losses": int(len(losers)),
                "win_rate_pct": round((len(winners) / len(subset)) * 100, 2) if len(subset) > 0 else 0.0,
                "gross_profit": gross_profit,
                "gross_loss": gross_loss,
                "net_pnl_points": round(sum(pnl_values), 2),
                "average_trade": round(np.mean(pnl_values), 2) if pnl_values else 0.0,
                "average_winner": round(np.mean(winners), 2) if winners else 0.0,
                "average_loser": round(np.mean(losers), 2) if losers else 0.0,
                "profit_factor": profit_factor,
                "expectancy": round(np.mean(pnl_values), 2) if pnl_values else 0.0,
                "best_trade": round(max(pnl_values), 2) if pnl_values else 0.0,
                "worst_trade": round(min(pnl_values), 2) if pnl_values else 0.0,
                "max_drawdown": round(max_dd, 2),
                "max_drawdown_duration": max_dd_duration,
                "average_holding_bricks": round(subset["holding_bricks"].astype(float).mean(), 2) if len(subset) > 0 else 0.0,
                "longest_losing_streak": longest_losing_streak(pnl_values),
            }
        )

    return pd.DataFrame(rows)


def build_grouped_trade_summary(trade_df: pd.DataFrame) -> pd.DataFrame:
    """
    Create a grouped summary by path and outcome label.

    This keeps the result review compact and readable.
    """
    if trade_df.empty:
        return pd.DataFrame()

    out = trade_df.copy()
    out["outcome_label"] = np.where(out["net_pnl_points"] > 0, "WIN", "LOSS_OR_FLAT")

    grouped = (
        out.groupby(["path_type", "outcome_label"], as_index=False)
        .agg(
            trades=("trade_id", "count"),
            total_net_pnl=("net_pnl_points", "sum"),
            average_net_pnl=("net_pnl_points", "mean"),
            average_hold=("holding_bricks", "mean"),
        )
    )

    grouped["total_net_pnl"] = grouped["total_net_pnl"].round(2)
    grouped["average_net_pnl"] = grouped["average_net_pnl"].round(2)
    grouped["average_hold"] = grouped["average_hold"].round(2)
    return grouped


# ============================================================
# SECTION 7 — BUILD A READABLE OPERATOR VERDICT
# ============================================================

def build_operator_verdict(metrics_df: pd.DataFrame) -> pd.DataFrame:
    """
    Produce a readable research verdict.

    This is intentionally simple and human-readable.
    The point is to summarise what matters, not to generate marketing copy.
    """
    rows: List[Dict[str, Any]] = []

    for _, row in metrics_df.iterrows():
        positives = []
        warnings = []
        next_step = []

        if row["net_pnl_points"] > 0:
            positives.append("Net result is positive.")
        else:
            warnings.append("Net result is non-positive.")

        if row["max_drawdown"] >= -2.0:
            positives.append("Drawdown is relatively contained in this sample.")
        else:
            warnings.append("Drawdown is meaningful relative to the sample size.")

        if row["longest_losing_streak"] >= 3:
            warnings.append("Losing streak clustering is noticeable.")
        else:
            positives.append("Losing streak profile is not extreme in this sample.")

        if row["profit_factor"] != np.inf and row["profit_factor"] < 1.2:
            warnings.append("Profit factor is not yet convincingly strong.")
        else:
            positives.append("Profit factor is at least respectable under this review path.")

        next_step.append("Compare this path against other settings before trusting it.")
        next_step.append("Carry the cleaner candidate paths into robustness work later in the module.")

        rows.append(
            {
                "path_type": row["path_type"],
                "positive_signals": " | ".join(positives) if positives else "None noted.",
                "warning_signals": " | ".join(warnings) if warnings else "No major warning signals in this small sample.",
                "next_step": " | ".join(next_step),
            }
        )

    return pd.DataFrame(rows)


# ============================================================
# SECTION 8 — OPTIONAL REPORTING CONTEXT
# ============================================================

def get_quantstats_status() -> pd.DataFrame:
    """
    Keep the lesson runnable even if QuantStats is not installed.
    """
    return pd.DataFrame(
        [
            {
                "library": "QuantStats",
                "installed": find_spec("quantstats") is not None,
                "lesson_4_role": "Optional reporting enhancement for performance analytics, drawdown views, and tear-sheet style summaries.",
                "course_rule": "Understand the internal logs and metrics first, then use reporting libraries to enhance review output.",
            }
        ]
    )


# ============================================================
# SECTION 9 — PRESENT THE LESSON OUTPUT CLEANLY
# ============================================================

def print_heading(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def main() -> None:
    config = ReviewConfig()

    df = build_demo_dataset()

    # Shared signal state used by both paths so the comparison is fair.
    signalled = add_feature_columns(
        df=df,
        fast_window=config.fast_window,
        slow_window=config.slow_window,
        stoch_window=config.stoch_window,
    )
    signalled = build_signal_state(signalled, config.stoch_threshold)

    # Fast-path review logs.
    fast_trades = extract_fast_trades(signalled)
    fast_trade_df = fast_trades_to_frame(fast_trades)

    # Event-driven review logs.
    _, event_log, order_blotter, event_trades = run_event_driven_path(df, config)
    event_log_df = events_to_frame(event_log)
    order_df = orders_to_frame(order_blotter)
    event_trade_df = event_trades_to_frame(event_trades)

    # Standardised review tables.
    review_trade_df = build_standard_trade_review_table(fast_trade_df, event_trade_df)

    # Metrics and views.
    metrics_df = calculate_metrics_by_path(review_trade_df)
    fast_equity_df = build_equity_curve(review_trade_df, "FAST_RESEARCH")
    event_equity_df = build_equity_curve(review_trade_df, "EVENT_DRIVEN")
    grouped_summary_df = build_grouped_trade_summary(review_trade_df)
    verdict_df = build_operator_verdict(metrics_df)
    quantstats_status_df = get_quantstats_status()

    print_heading("MODULE 5 LESSON 4 — CLEAN TRADE LOGS AND RESULT VIEWS")
    print("This lesson turns raw research output into a clean, reviewable result layer.")
    print("The point is not to make the backtest look exciting.")
    print("The point is to make the research output readable, auditable, and decision-useful.")

    print_heading("REVIEW CONFIG")
    print(pd.DataFrame([asdict(config)]).to_string(index=False))

    print_heading("DEMO DATASET")
    print(df.to_string(index=False))

    print_heading("FAST-PATH TRADE LOG")
    print(fast_trade_df.to_string(index=False))

    print_heading("EVENT-DRIVEN EVENT LOG")
    print(event_log_df.to_string(index=False))

    print_heading("EVENT-DRIVEN ORDER BLOTTER")
    print(order_df.to_string(index=False))

    print_heading("EVENT-DRIVEN TRADE LOG")
    print(event_trade_df.to_string(index=False))

    print_heading("STANDARDISED COMBINED REVIEW TABLE")
    print(review_trade_df.to_string(index=False))

    print_heading("SUMMARY METRICS BY PATH")
    print(metrics_df.to_string(index=False))

    print_heading("FAST-PATH EQUITY AND DRAWDOWN VIEW")
    print(fast_equity_df.to_string(index=False))

    print_heading("EVENT-DRIVEN EQUITY AND DRAWDOWN VIEW")
    print(event_equity_df.to_string(index=False))

    print_heading("GROUPED TRADE SUMMARY")
    print(grouped_summary_df.to_string(index=False))

    print_heading("READABLE OPERATOR VERDICT")
    print(verdict_df.to_string(index=False))

    print_heading("OPTIONAL REPORTING CONTEXT — QUANTSTATS")
    print(quantstats_status_df.to_string(index=False))

    print_heading("LESSON 4 CONCLUSION")
    print("The trade log is the core record of what happened.")
    print("The event log explains how it happened.")
    print("Metrics must come from clean logs, not from vague impressions.")
    print("Drawdown and streak views matter because they show what had to be endured, not just what was earned.")
    print("A readable review summary turns research output into usable judgment.")
    print("That is what makes the research layer genuinely valuable.")


if __name__ == "__main__":
    main()