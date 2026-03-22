from __future__ import annotations

"""
M5L3_event_driven_validation.py

Lesson purpose:
- Build the event-driven validation path for Module 5
- Show how a strategy becomes a process rather than a static signal column
- Model signal -> risk -> order -> fill -> position -> exit flow
- Introduce state, queueing, slippage, commission, and event logs
- Compare fast research output with a more honest event-driven path

This is NOT the full execution engine.
It is the research-layer validation path that better prepares the bot
for later risk and execution work.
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
    Build a small synthetic Renko-style sequence for teaching.

    This is deliberately controlled.
    We want a dataset that clearly shows:
    - trend
    - pullback
    - re-entry
    - signal changes
    - the difference between a fast view and a stateful process view
    """
    closes = [
        100, 101, 102, 101, 103, 104, 103, 105, 106, 107,
        105, 104, 106, 108, 109, 107, 106, 108, 110, 111,
        109, 108, 110, 112, 113, 111, 110, 112, 114, 115
    ]

    timestamps = pd.date_range("2026-01-07 09:30:00", periods=len(closes), freq="5min")

    df = pd.DataFrame(
        {
            "timestamp": timestamps,
            "brick_id": range(1, len(closes) + 1),
            "close": closes,
        }
    )

    # Basic OHLC structure to make the data look like a familiar market series.
    df["open"] = df["close"].shift(1).fillna(df["close"])
    df["high"] = df[["open", "close"]].max(axis=1) + 0.25
    df["low"] = df[["open", "close"]].min(axis=1) - 0.25
    df["price_change"] = df["close"].diff().fillna(0)

    return df


# ============================================================
# SECTION 2 — BUILD FEATURES AND SIGNAL STATE
# ============================================================

def add_feature_columns(
    df: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    stoch_window: int = 5,
) -> pd.DataFrame:
    """
    Build a compact feature layer for the event-driven lesson.

    This does NOT replace Module 3.
    It is simply enough to produce a clear research signal state.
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
    Build a simple vectorised LONG / FLAT research signal.

    We keep the signal construction clean and fast, then force that signal
    through a slower event-driven validation model later in the file.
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
# SECTION 3 — BUILD A FAST REFERENCE COMPARISON PATH
# ============================================================

@dataclass
class FastTrade:
    trade_id: int
    entry_index: int
    exit_index: int
    entry_time: str
    exit_time: str
    entry_price: float
    exit_price: float
    holding_bricks: int
    pnl_points: float
    notes: str


def extract_fast_reference_trades(df: pd.DataFrame) -> List[FastTrade]:
    """
    Quick same-close trade extraction so we can compare Lesson 2 style output
    with Lesson 3 event-driven output.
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

            trades.append(
                FastTrade(
                    trade_id=trade_id,
                    entry_index=int(entry_index),
                    exit_index=int(exit_index),
                    entry_time=str(df.loc[entry_index, "timestamp"]),
                    exit_time=str(df.loc[exit_index, "timestamp"]),
                    entry_price=float(entry_price),
                    exit_price=float(exit_price),
                    holding_bricks=int(exit_index - entry_index),
                    pnl_points=round(exit_price - entry_price, 2),
                    notes="Fast reference path: same-close entry and exit, no costs, no delay.",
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
            FastTrade(
                trade_id=trade_id,
                entry_index=int(entry_index),
                exit_index=int(exit_index),
                entry_time=str(df.loc[entry_index, "timestamp"]),
                exit_time=str(df.loc[exit_index, "timestamp"]),
                entry_price=float(entry_price),
                exit_price=float(exit_price),
                holding_bricks=int(exit_index - entry_index),
                pnl_points=round(exit_price - entry_price, 2),
                notes="Fast reference path: forced final close at end of sample.",
            )
        )

    return trades


def summarise_fast_trades(trades: List[FastTrade]) -> Dict[str, Any]:
    if not trades:
        return {
            "path": "FAST_REFERENCE",
            "total_trades": 0,
            "wins": 0,
            "losses": 0,
            "win_rate_pct": 0.0,
            "net_pnl_points": 0.0,
            "average_trade": 0.0,
            "best_trade": 0.0,
            "worst_trade": 0.0,
        }

    pnl_values = [t.pnl_points for t in trades]
    wins = [p for p in pnl_values if p > 0]
    losses = [p for p in pnl_values if p <= 0]

    return {
        "path": "FAST_REFERENCE",
        "total_trades": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": round((len(wins) / len(trades)) * 100, 2),
        "net_pnl_points": round(sum(pnl_values), 2),
        "average_trade": round(np.mean(pnl_values), 2),
        "best_trade": round(max(pnl_values), 2),
        "worst_trade": round(min(pnl_values), 2),
    }


# ============================================================
# SECTION 4 — DEFINE EVENT-DRIVEN VALIDATION OBJECTS
# ============================================================

@dataclass
class ValidationConfig:
    fast_window: int = 5
    slow_window: int = 7
    stoch_threshold: float = 65.0
    stoch_window: int = 5
    quantity: float = 1.0
    entry_fill_delay_bars: int = 1
    exit_fill_delay_bars: int = 1
    slippage_points: float = 0.25
    commission_per_side: float = 0.10
    force_close_last_bar: bool = True


@dataclass
class RiskVerdict:
    approved: bool
    reason: str
    verdict_code: str


@dataclass
class OrderRecord:
    order_id: int
    order_type: str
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
class EventRecord:
    event_id: int
    bar_index: int
    timestamp: str
    stage: str
    action: str
    state_before: str
    state_after: str
    details: str


@dataclass
class TradeRecord:
    trade_id: int
    entry_order_id: int
    exit_order_id: int
    entry_index: int
    exit_index: int
    entry_time: str
    exit_time: str
    entry_price: float
    exit_price: float
    quantity: float
    gross_pnl_points: float
    net_pnl_points: float
    holding_bricks: int
    entry_reason: str
    exit_reason: str
    notes: str


# ============================================================
# SECTION 5 — RESEARCH-TIME RISK GATE
# ============================================================

def evaluate_research_risk_gate(
    signal_action: str,
    current_state: str,
    feature_ready: bool,
) -> RiskVerdict:
    """
    This is NOT the full Module 6 risk engine.

    It is a research-time gate used to prove the architecture:
    signal -> risk verdict -> order -> fill

    We keep it deliberately simple:
    - entries require feature readiness
    - entries are blocked if already in a position
    - exits are blocked if flat
    """
    if signal_action == "ENTER_LONG":
        if not feature_ready:
            return RiskVerdict(False, "Features are not ready yet.", "BLOCK_NOT_READY")
        if current_state != "FLAT":
            return RiskVerdict(False, "Entry blocked because a position is already open.", "BLOCK_ALREADY_LONG")
        return RiskVerdict(True, "Entry approved by the research-time risk gate.", "APPROVED_ENTRY")

    if signal_action == "EXIT_LONG":
        if current_state != "LONG":
            return RiskVerdict(False, "Exit blocked because there is no open long position.", "BLOCK_NO_POSITION")
        return RiskVerdict(True, "Exit approved by the research-time risk gate.", "APPROVED_EXIT")

    return RiskVerdict(False, "Unknown signal action.", "BLOCK_UNKNOWN")


# ============================================================
# SECTION 6 — RUN THE EVENT-DRIVEN VALIDATION ENGINE
# ============================================================

def run_event_driven_validation(
    df: pd.DataFrame,
    config: ValidationConfig,
) -> Tuple[pd.DataFrame, List[OrderRecord], List[EventRecord], List[TradeRecord]]:
    """
    Run the event-driven validation path.

    Core flow:
    1. Build feature columns and vectorised signal state
    2. Walk forward row by row
    3. Convert signal changes into discrete signal events
    4. Pass signal events through a research-time risk gate
    5. Queue approved orders
    6. Fill queued orders on later bars
    7. Update position state only when fills occur
    8. Log every major event
    9. Convert closed positions into trade records
    """
    signalled_df = add_feature_columns(
        df=df,
        fast_window=config.fast_window,
        slow_window=config.slow_window,
        stoch_window=config.stoch_window,
    )
    signalled_df = build_signal_state(
        df=signalled_df,
        stoch_threshold=config.stoch_threshold,
    )

    orders: List[OrderRecord] = []
    events: List[EventRecord] = []
    trades: List[TradeRecord] = []

    state = "FLAT"
    open_position: Optional[Dict[str, Any]] = None
    event_id = 1
    order_id = 1
    trade_id = 1

    def log_event(bar_index: int, stage: str, action: str, state_before: str, state_after: str, details: str) -> None:
        nonlocal event_id
        events.append(
            EventRecord(
                event_id=event_id,
                bar_index=int(bar_index),
                timestamp=str(signalled_df.loc[bar_index, "timestamp"]),
                stage=stage,
                action=action,
                state_before=state_before,
                state_after=state_after,
                details=details,
            )
        )
        event_id += 1

    for i in range(len(signalled_df)):
        current_time = str(signalled_df.loc[i, "timestamp"])
        current_close = float(signalled_df.loc[i, "close"])
        current_signal = signalled_df.loc[i, "signal_state"]
        previous_signal = signalled_df.loc[i - 1, "signal_state"] if i > 0 else "FLAT"
        feature_ready = bool(signalled_df.loc[i, "feature_ready"])

        # ----------------------------------------------------
        # A) First process queued orders that are due to fill now
        # ----------------------------------------------------
        due_orders = [o for o in orders if o.status == "QUEUED" and o.planned_fill_index == i]

        for order in due_orders:
            state_before_fill = state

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
                    "quantity": config.quantity,
                    "entry_reason": order.notes,
                }
                state = "LONG"

                log_event(
                    bar_index=i,
                    stage="FILL",
                    action="ENTRY_FILLED",
                    state_before=state_before_fill,
                    state_after=state,
                    details=f"Entry order {order.order_id} filled at {fill_price}.",
                )

            elif order.side == "SELL":
                fill_price = round(current_close - config.slippage_points, 2)
                order.status = "FILLED"
                order.filled_index = i
                order.filled_time = current_time
                order.filled_price = fill_price

                if open_position is not None:
                    gross_pnl = round((fill_price - open_position["entry_price"]) * config.quantity, 2)
                    total_commission = round(config.commission_per_side * 2 * config.quantity, 2)
                    net_pnl = round(gross_pnl - total_commission, 2)

                    trades.append(
                        TradeRecord(
                            trade_id=trade_id,
                            entry_order_id=int(open_position["entry_order_id"]),
                            exit_order_id=int(order.order_id),
                            entry_index=int(open_position["entry_index"]),
                            exit_index=i,
                            entry_time=str(open_position["entry_time"]),
                            exit_time=current_time,
                            entry_price=float(open_position["entry_price"]),
                            exit_price=fill_price,
                            quantity=float(config.quantity),
                            gross_pnl_points=gross_pnl,
                            net_pnl_points=net_pnl,
                            holding_bricks=int(i - open_position["entry_index"]),
                            entry_reason=str(open_position["entry_reason"]),
                            exit_reason=order.notes,
                            notes="Event-driven path: queued order, delayed fill, slippage, and commission applied.",
                        )
                    )
                    trade_id += 1

                open_position = None
                state = "FLAT"

                log_event(
                    bar_index=i,
                    stage="FILL",
                    action="EXIT_FILLED",
                    state_before=state_before_fill,
                    state_after=state,
                    details=f"Exit order {order.order_id} filled at {fill_price}.",
                )

        # ----------------------------------------------------
        # B) Then detect new signal actions on this bar
        # ----------------------------------------------------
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
                details=f"Signal state changed from {previous_signal} to {current_signal}.",
            )

            # ------------------------------------------------
            # C) Pass the signal through the research-time gate
            # ------------------------------------------------
            verdict = evaluate_research_risk_gate(
                signal_action=signal_action,
                current_state=state,
                feature_ready=feature_ready,
            )

            log_event(
                bar_index=i,
                stage="RISK",
                action=verdict.verdict_code,
                state_before=state,
                state_after=state,
                details=verdict.reason,
            )

            # ------------------------------------------------
            # D) If approved, queue the order
            # ------------------------------------------------
            if verdict.approved:
                if signal_action == "ENTER_LONG":
                    fill_index = min(i + config.entry_fill_delay_bars, len(signalled_df) - 1)
                    side = "BUY"
                else:
                    fill_index = min(i + config.exit_fill_delay_bars, len(signalled_df) - 1)
                    side = "SELL"

                new_order = OrderRecord(
                    order_id=order_id,
                    order_type="MARKET_NEXT_STEP",
                    side=side,
                    submit_index=i,
                    submit_time=current_time,
                    requested_price=current_close,
                    planned_fill_index=fill_index,
                    planned_fill_time=str(signalled_df.loc[fill_index, "timestamp"]),
                    status="QUEUED",
                    filled_index=None,
                    filled_time=None,
                    filled_price=None,
                    notes=f"{signal_action} approved and queued for later fill.",
                )
                orders.append(new_order)

                log_event(
                    bar_index=i,
                    stage="ORDER",
                    action="ORDER_QUEUED",
                    state_before=state,
                    state_after=state,
                    details=f"Order {order_id} queued as {side} for planned fill at index {fill_index}.",
                )

                order_id += 1

    # --------------------------------------------------------
    # E) Force close on the last bar if still open
    # --------------------------------------------------------
    if config.force_close_last_bar and open_position is not None:
        last_index = len(signalled_df) - 1
        last_time = str(signalled_df.loc[last_index, "timestamp"])
        last_close = float(signalled_df.loc[last_index, "close"])
        fill_price = round(last_close - config.slippage_points, 2)

        gross_pnl = round((fill_price - open_position["entry_price"]) * config.quantity, 2)
        total_commission = round(config.commission_per_side * 2 * config.quantity, 2)
        net_pnl = round(gross_pnl - total_commission, 2)

        forced_exit_order_id = order_id

        orders.append(
            OrderRecord(
                order_id=forced_exit_order_id,
                order_type="FORCED_CLOSE_LAST_BAR",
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
                notes="Forced final exit because data ended with an open position.",
            )
        )

        trades.append(
            TradeRecord(
                trade_id=trade_id,
                entry_order_id=int(open_position["entry_order_id"]),
                exit_order_id=int(forced_exit_order_id),
                entry_index=int(open_position["entry_index"]),
                exit_index=last_index,
                entry_time=str(open_position["entry_time"]),
                exit_time=last_time,
                entry_price=float(open_position["entry_price"]),
                exit_price=fill_price,
                quantity=float(config.quantity),
                gross_pnl_points=gross_pnl,
                net_pnl_points=net_pnl,
                holding_bricks=int(last_index - open_position["entry_index"]),
                entry_reason=str(open_position["entry_reason"]),
                exit_reason="Forced final close",
                notes="Event-driven path: position force-closed at end of dataset.",
            )
        )

        log_event(
            bar_index=last_index,
            stage="FORCE_CLOSE",
            action="FORCED_EXIT",
            state_before="LONG",
            state_after="FLAT",
            details=f"Position force-closed on the final bar at {fill_price}.",
        )

        open_position = None
        state = "FLAT"

    return signalled_df, orders, events, trades


# ============================================================
# SECTION 7 — CALCULATE VALIDATION METRICS AND EQUITY
# ============================================================

def orders_to_frame(orders: List[OrderRecord]) -> pd.DataFrame:
    if not orders:
        return pd.DataFrame(columns=list(OrderRecord.__annotations__.keys()))
    return pd.DataFrame([asdict(o) for o in orders])


def events_to_frame(events: List[EventRecord]) -> pd.DataFrame:
    if not events:
        return pd.DataFrame(columns=list(EventRecord.__annotations__.keys()))
    return pd.DataFrame([asdict(e) for e in events])


def trades_to_frame(trades: List[TradeRecord]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame(columns=list(TradeRecord.__annotations__.keys()))
    return pd.DataFrame([asdict(t) for t in trades])


def build_validation_equity_curve(trades: List[TradeRecord]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame(columns=["trade_id", "exit_time", "trade_net_pnl", "equity", "peak_equity", "drawdown"])

    pnl_values = [float(t.net_pnl_points) for t in trades]
    equity = np.cumsum(pnl_values)
    peak_equity = np.maximum.accumulate(equity)
    drawdown = equity - peak_equity

    return pd.DataFrame(
        {
            "trade_id": [t.trade_id for t in trades],
            "exit_time": [t.exit_time for t in trades],
            "trade_net_pnl": pnl_values,
            "equity": np.round(equity, 2),
            "peak_equity": np.round(peak_equity, 2),
            "drawdown": np.round(drawdown, 2),
        }
    )


def calculate_validation_metrics(trades: List[TradeRecord]) -> Dict[str, Any]:
    if not trades:
        return {
            "path": "EVENT_DRIVEN_VALIDATION",
            "total_trades": 0,
            "wins": 0,
            "losses": 0,
            "win_rate_pct": 0.0,
            "gross_pnl_points": 0.0,
            "net_pnl_points": 0.0,
            "average_trade": 0.0,
            "best_trade": 0.0,
            "worst_trade": 0.0,
            "max_drawdown": 0.0,
            "average_holding_bricks": 0.0,
        }

    pnl_values = [float(t.net_pnl_points) for t in trades]
    winners = [p for p in pnl_values if p > 0]
    losers = [p for p in pnl_values if p <= 0]

    equity_df = build_validation_equity_curve(trades)
    max_drawdown = float(round(equity_df["drawdown"].min(), 2)) if not equity_df.empty else 0.0

    return {
        "path": "EVENT_DRIVEN_VALIDATION",
        "total_trades": int(len(trades)),
        "wins": int(len(winners)),
        "losses": int(len(losers)),
        "win_rate_pct": float(round((len(winners) / len(trades)) * 100, 2)),
        "gross_pnl_points": float(round(sum([t.gross_pnl_points for t in trades]), 2)),
        "net_pnl_points": float(round(sum(pnl_values), 2)),
        "average_trade": float(round(np.mean(pnl_values), 2)),
        "best_trade": float(round(max(pnl_values), 2)),
        "worst_trade": float(round(min(pnl_values), 2)),
        "max_drawdown": max_drawdown,
        "average_holding_bricks": float(round(np.mean([t.holding_bricks for t in trades]), 2)),
    }


# ============================================================
# SECTION 8 — OPTIONAL FRAMEWORK CONTEXT
# ============================================================

def get_backtrader_status() -> pd.DataFrame:
    """
    Keep the lesson runnable even if Backtrader is not installed.

    The point here is to place Backtrader in the module properly,
    not to make the reference lesson dependent on it.
    """
    installed = find_spec("backtrader") is not None
    return pd.DataFrame(
        [
            {
                "library": "Backtrader",
                "installed": installed,
                "lesson_3_role": "Professional stateful framework context for event-driven strategy / order handling.",
                "course_rule": "Understand the transparent reference validator first, then use frameworks as comparison tools.",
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
    config = ValidationConfig()

    df = build_demo_dataset()

    # Build the signal state once so both the fast and event-driven views
    # are looking at the same underlying strategy logic.
    signalled_df = add_feature_columns(
        df=df,
        fast_window=config.fast_window,
        slow_window=config.slow_window,
        stoch_window=config.stoch_window,
    )
    signalled_df = build_signal_state(
        df=signalled_df,
        stoch_threshold=config.stoch_threshold,
    )

    # Fast reference comparison.
    fast_trades = extract_fast_reference_trades(signalled_df)
    fast_summary = summarise_fast_trades(fast_trades)

    # Event-driven validation path.
    validated_df, orders, events, trades = run_event_driven_validation(df=df, config=config)
    event_df = events_to_frame(events)
    order_df = orders_to_frame(orders)
    trade_df = trades_to_frame(trades)
    validation_metrics = calculate_validation_metrics(trades)
    equity_df = build_validation_equity_curve(trades)

    backtrader_status_df = get_backtrader_status()

    print_heading("MODULE 5 LESSON 3 — BUILD THE EVENT-DRIVEN VALIDATION PATH")
    print("This lesson builds the realism lane of the research layer.")
    print("The path is slower than the fast research engine, but it is closer to process reality.")
    print("We now model signal -> risk -> order -> fill -> position -> exit flow.")

    print_heading("VALIDATION CONFIG")
    print(pd.DataFrame([asdict(config)]).to_string(index=False))

    print_heading("DEMO DATASET")
    print(df.to_string(index=False))

    print_heading("FEATURE + SIGNAL PREVIEW")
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

    print_heading("FAST REFERENCE SUMMARY (FOR COMPARISON)")
    print(pd.DataFrame([fast_summary]).to_string(index=False))

    print_heading("EVENT LOG")
    print(event_df.to_string(index=False))

    print_heading("ORDER BLOTTER")
    print(order_df.to_string(index=False))

    print_heading("CLOSED TRADES")
    print(trade_df.to_string(index=False))

    print_heading("EVENT-DRIVEN VALIDATION METRICS")
    print(pd.DataFrame([validation_metrics]).to_string(index=False))

    print_heading("EVENT-DRIVEN EQUITY CURVE")
    print(equity_df.to_string(index=False))

    print_heading("FAST VS EVENT-DRIVEN COMPARISON")
    comparison_df = pd.DataFrame(
        [
            {
                "path": "FAST_REFERENCE",
                "headline": f"net_pnl_points = {fast_summary['net_pnl_points']}",
                "character": "Signal acts immediately, no queue, no friction, no stateful order flow.",
            },
            {
                "path": "EVENT_DRIVEN_VALIDATION",
                "headline": f"net_pnl_points = {validation_metrics['net_pnl_points']}",
                "character": "Signal moves through risk, order queue, delayed fill, slippage, commission, and state changes.",
            },
        ]
    )
    print(comparison_df.to_string(index=False))

    print_heading("OPTIONAL FRAMEWORK CONTEXT — BACKTRADER")
    print(backtrader_status_df.to_string(index=False))

    print_heading("LESSON 3 CONCLUSION")
    print("The fast path helps us explore.")
    print("The event-driven path helps us stay honest.")
    print("State, queueing, fills, and friction change the story.")
    print("That is why event-driven validation matters before formal risk and execution layers.")


if __name__ == "__main__":
    main()