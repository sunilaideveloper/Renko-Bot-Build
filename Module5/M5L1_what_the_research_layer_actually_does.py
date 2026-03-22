from __future__ import annotations

"""
M5L1_what_the_research_layer_actually_does.py

Lesson purpose:
- Show why "looks good" is not enough
- Show the difference between a fast research view and a more realistic event-driven view
- Show where professional backtest libraries fit into Module 5

This is NOT the full backtest engine for Module 5.
This is the orientation lesson that makes the rest of the module make sense.
"""

from dataclasses import dataclass, asdict
from importlib.util import find_spec
from typing import List, Optional, Dict, Any
import pandas as pd


# ============================================================
# SECTION 1 — BUILD A SMALL RENKO-STYLE DEMO DATASET
# ============================================================

def build_demo_dataset() -> pd.DataFrame:
    """
    Build a deliberately small synthetic Renko-style dataset.

    The goal here is not market realism.
    The goal is teaching clarity:
    - the sequence is easy to read
    - the signal state is easy to see
    - the difference between test styles becomes visible quickly
    """
    closes = [100, 101, 102, 103, 102, 101, 103, 105, 104, 106, 105, 103, 102, 104, 107, 106]
    signal_state = [
        "FLAT", "FLAT",
        "LONG", "LONG", "LONG",
        "FLAT",
        "LONG", "LONG", "LONG", "LONG",
        "FLAT", "FLAT", "FLAT",
        "LONG", "LONG",
        "FLAT",
    ]

    timestamps = pd.date_range("2026-01-05 09:30:00", periods=len(closes), freq="5min")

    df = pd.DataFrame(
        {
            "timestamp": timestamps,
            "brick_id": range(1, len(closes) + 1),
            "close": closes,
            "signal_state": signal_state,
        }
    )

    # Helpful teaching fields so students can visually read the sequence.
    df["price_change"] = df["close"].diff().fillna(0)
    df["direction"] = df["price_change"].apply(lambda x: "UP" if x > 0 else ("DOWN" if x < 0 else "FLAT"))
    df["signal_change"] = df["signal_state"].ne(df["signal_state"].shift(1)).fillna(True)

    return df


# ============================================================
# SECTION 2 — CREATE THE "LOOKS GOOD ON A CHART" VIEW
# ============================================================

def build_chart_impression_summary(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Create a deliberately naive summary.

    This imitates what many traders do:
    - look at the chart
    - see some nice directional patches
    - assume the strategy must be good

    It is intentionally superficial.
    """
    long_rows = df[df["signal_state"] == "LONG"]
    total_long_bricks = len(long_rows)
    up_long_bricks = int((long_rows["price_change"] > 0).sum())
    down_long_bricks = int((long_rows["price_change"] < 0).sum())

    signal_windows = []
    start_idx = None

    for i in range(len(df)):
        current_state = df.loc[i, "signal_state"]
        previous_state = df.loc[i - 1, "signal_state"] if i > 0 else "FLAT"

        if previous_state != "LONG" and current_state == "LONG":
            start_idx = i

        if previous_state == "LONG" and current_state != "LONG" and start_idx is not None:
            signal_windows.append((start_idx, i))
            start_idx = None

    return {
        "total_long_bricks": total_long_bricks,
        "up_long_bricks": up_long_bricks,
        "down_long_bricks": down_long_bricks,
        "signal_windows": signal_windows,
        "visual_takeaway": (
            "The signal seems to catch several upward patches, which could easily create false confidence "
            "if we only judge it by eye."
        ),
    }


# ============================================================
# SECTION 3 — BUILD THE FAST RESEARCH VIEW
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
    pnl_points: float
    notes: str


def extract_fast_research_trades(df: pd.DataFrame) -> List[Trade]:
    """
    Fast research assumptions:
    - signal changes are acted on immediately
    - entry and exit happen at the same row close
    - no slippage
    - no commission
    - no order queue
    - no fill lag

    This is useful for:
    - fast exploration
    - rough parameter comparison
    - getting a quick read on whether an idea deserves more work

    It is NOT the same thing as realistic validation.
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
                    direction="LONG",
                    pnl_points=round(exit_price - entry_price, 2),
                    notes="Fast research path: same-close entry/exit, no costs, no lag.",
                )
            )

            trade_id += 1
            in_position = False
            entry_index = None
            entry_price = None

    return trades


def summarise_trades(trades: List[Trade], label: str) -> Dict[str, Any]:
    if not trades:
        return {
            "label": label,
            "total_trades": 0,
            "wins": 0,
            "losses": 0,
            "win_rate": 0.0,
            "net_pnl_points": 0.0,
            "average_trade": 0.0,
            "best_trade": 0.0,
            "worst_trade": 0.0,
        }

    pnl_values = [t.pnl_points for t in trades]
    wins = sum(1 for p in pnl_values if p > 0)
    losses = sum(1 for p in pnl_values if p <= 0)

    return {
        "label": label,
        "total_trades": len(trades),
        "wins": wins,
        "losses": losses,
        "win_rate": round((wins / len(trades)) * 100, 2),
        "net_pnl_points": round(sum(pnl_values), 2),
        "average_trade": round(sum(pnl_values) / len(pnl_values), 2),
        "best_trade": round(max(pnl_values), 2),
        "worst_trade": round(min(pnl_values), 2),
    }


# ============================================================
# SECTION 4 — BUILD THE EVENT-DRIVEN VALIDATION VIEW
# ============================================================

@dataclass
class ValidationEvent:
    event_index: int
    timestamp: str
    event_type: str
    market_close: float
    working_price: Optional[float]
    notes: str


def run_event_driven_validation(df: pd.DataFrame, fill_cost_points: float = 0.25) -> tuple[List[Trade], List[ValidationEvent]]:
    """
    More realistic validation assumptions:
    - a signal does not instantly become a filled trade
    - entries are queued first
    - fills happen on the next available brick
    - exits are also queued then filled later
    - a fill cost is applied

    This is still simplified.
    But it is already more honest than a pure same-close research shortcut.
    """
    trades: List[Trade] = []
    events: List[ValidationEvent] = []

    state = "FLAT"
    pending_action: Optional[str] = None
    entry_index: Optional[int] = None
    entry_price: Optional[float] = None
    trade_id = 1

    for i in range(len(df)):
        current_time = str(df.loc[i, "timestamp"])
        current_close = float(df.loc[i, "close"])
        current_signal = df.loc[i, "signal_state"]
        previous_signal = df.loc[i - 1, "signal_state"] if i > 0 else "FLAT"

        # 1) First, process any queued action from the previous bar / brick.
        if pending_action == "ENTER":
            state = "LONG"
            entry_index = i
            entry_price = current_close + fill_cost_points

            events.append(
                ValidationEvent(
                    event_index=i,
                    timestamp=current_time,
                    event_type="FILL_ENTRY",
                    market_close=current_close,
                    working_price=round(entry_price, 2),
                    notes="Entry filled one step later with a fill-cost adjustment.",
                )
            )
            pending_action = None

        elif pending_action == "EXIT" and state == "LONG":
            exit_index = i
            exit_price = current_close - fill_cost_points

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
                    pnl_points=round(exit_price - entry_price, 2),
                    notes="Event-driven path: queued fills plus fill cost.",
                )
            )

            events.append(
                ValidationEvent(
                    event_index=i,
                    timestamp=current_time,
                    event_type="FILL_EXIT",
                    market_close=current_close,
                    working_price=round(exit_price, 2),
                    notes="Exit filled one step later with a fill-cost adjustment.",
                )
            )

            trade_id += 1
            state = "FLAT"
            entry_index = None
            entry_price = None
            pending_action = None

        # 2) Then decide what should happen next, based on the current signal state.
        if state == "FLAT" and previous_signal != "LONG" and current_signal == "LONG":
            if i < len(df) - 1:
                pending_action = "ENTER"
                events.append(
                    ValidationEvent(
                        event_index=i,
                        timestamp=current_time,
                        event_type="QUEUE_ENTRY",
                        market_close=current_close,
                        working_price=None,
                        notes="Signal turned long. Entry is queued for the next available step.",
                    )
                )

        elif state == "LONG" and previous_signal == "LONG" and current_signal != "LONG":
            if i < len(df) - 1:
                pending_action = "EXIT"
                events.append(
                    ValidationEvent(
                        event_index=i,
                        timestamp=current_time,
                        event_type="QUEUE_EXIT",
                        market_close=current_close,
                        working_price=None,
                        notes="Signal left long. Exit is queued for the next available step.",
                    )
                )
            else:
                # If the dataset ends here, force the final close.
                exit_index = i
                exit_price = current_close - fill_cost_points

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
                        pnl_points=round(exit_price - entry_price, 2),
                        notes="Forced final exit at end of data.",
                    )
                )

                events.append(
                    ValidationEvent(
                        event_index=i,
                        timestamp=current_time,
                        event_type="FORCE_EXIT_LAST_BAR",
                        market_close=current_close,
                        working_price=round(exit_price, 2),
                        notes="Dataset ended while trade was open, so the position was forced closed.",
                    )
                )

                trade_id += 1
                state = "FLAT"
                entry_index = None
                entry_price = None
                pending_action = None

    return trades, events


# ============================================================
# SECTION 5 — SHOW WHERE PROFESSIONAL LIBRARIES FIT
# ============================================================

def check_library_availability() -> pd.DataFrame:
    """
    This does NOT use the libraries yet.
    It simply shows students where they fit inside Module 5.
    """
    library_map = [
        {
            "library": "vectorbt",
            "installed": find_spec("vectorbt") is not None,
            "module_5_role": "Fast research acceleration, parameter sweeps, rapid exploration.",
        },
        {
            "library": "backtesting.py",
            "installed": find_spec("backtesting") is not None,
            "module_5_role": "Framework-style fast backtest comparison and cleaner research wrappers.",
        },
        {
            "library": "Backtrader",
            "installed": find_spec("backtrader") is not None,
            "module_5_role": "More stateful strategy / order / event-driven style validation.",
        },
        {
            "library": "QuantStats",
            "installed": find_spec("quantstats") is not None,
            "module_5_role": "Reporting, metrics, drawdown analysis, result review overlays.",
        },
    ]

    return pd.DataFrame(library_map)


# ============================================================
# SECTION 6 — PRESENT THE LESSON OUTPUT CLEANLY
# ============================================================

def trades_to_frame(trades: List[Trade]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame(columns=list(Trade.__annotations__.keys()))
    return pd.DataFrame([asdict(t) for t in trades])


def events_to_frame(events: List[ValidationEvent]) -> pd.DataFrame:
    if not events:
        return pd.DataFrame(columns=list(ValidationEvent.__annotations__.keys()))
    return pd.DataFrame([asdict(e) for e in events])


def print_heading(title: str) -> None:
    print("\n" + "=" * 90)
    print(title)
    print("=" * 90)


def main() -> None:
    df = build_demo_dataset()

    chart_view = build_chart_impression_summary(df)
    fast_trades = extract_fast_research_trades(df)
    fast_summary = summarise_trades(fast_trades, label="FAST_RESEARCH")
    event_trades, event_events = run_event_driven_validation(df, fill_cost_points=0.25)
    event_summary = summarise_trades(event_trades, label="EVENT_DRIVEN_VALIDATION")
    library_df = check_library_availability()

    print_heading("MODULE 5 LESSON 1 — WHAT THE RESEARCH LAYER ACTUALLY DOES")
    print("This lesson demonstrates why a strategy that looks fine by eye can tell very different stories")
    print("once we compare a fast research shortcut with a more honest event-driven validation view.")

    print_heading("DEMO DATASET")
    print(df.to_string(index=False))

    print_heading("CHART IMPRESSION SUMMARY")
    print(f"Total LONG bricks: {chart_view['total_long_bricks']}")
    print(f"LONG bricks moving up: {chart_view['up_long_bricks']}")
    print(f"LONG bricks moving down: {chart_view['down_long_bricks']}")
    print(f"Signal windows (start_index, exit_index): {chart_view['signal_windows']}")
    print(f"Naive visual takeaway: {chart_view['visual_takeaway']}")

    print_heading("FAST RESEARCH TRADES")
    print(trades_to_frame(fast_trades).to_string(index=False))
    print("\nFAST RESEARCH SUMMARY")
    print(pd.DataFrame([fast_summary]).to_string(index=False))

    print_heading("EVENT-DRIVEN VALIDATION EVENTS")
    print(events_to_frame(event_events).to_string(index=False))

    print_heading("EVENT-DRIVEN VALIDATION TRADES")
    print(trades_to_frame(event_trades).to_string(index=False))
    print("\nEVENT-DRIVEN VALIDATION SUMMARY")
    print(pd.DataFrame([event_summary]).to_string(index=False))

    print_heading("COMPARISON TAKEAWAY")
    comparison_df = pd.DataFrame(
        [
            {
                "view": "CHART IMPRESSION",
                "headline": "Looks visually promising",
                "warning": "No trade accounting. No fill realism. No honest P&L discipline.",
            },
            {
                "view": "FAST RESEARCH",
                "headline": f"Net P&L = {fast_summary['net_pnl_points']} points",
                "warning": "Useful for exploration, but assumes immediate action and clean fills.",
            },
            {
                "view": "EVENT-DRIVEN VALIDATION",
                "headline": f"Net P&L = {event_summary['net_pnl_points']} points",
                "warning": "Closer to process reality because signals, fills, and exits happen through time.",
            },
        ]
    )
    print(comparison_df.to_string(index=False))

    print_heading("LIBRARY ROADMAP FOR MODULE 5")
    print(library_df.to_string(index=False))

    print_heading("LESSON 1 CONCLUSION")
    print("A strategy layer produces trade intent.")
    print("A research layer tests that intent.")
    print("A fast backtest helps us explore.")
    print("An event-driven validator helps us stay honest.")
    print("Libraries will accelerate later lessons, but they should not replace understanding.")


if __name__ == "__main__":
    main()