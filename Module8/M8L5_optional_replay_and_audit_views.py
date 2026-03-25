# module8_lesson5_optional_replay_and_audit_views.py

"""
MODULE 8 - LESSON 5
Add Optional Replay and Audit Views

PURPOSE
-------
This file builds a controlled replay and audit surface for the dashboard.

It does NOT replace the main dashboard.
It does NOT try to become a giant admin console.

It does one job clearly:

give the operator structured ways to review what happened earlier.

WHY THIS FILE EXISTS
--------------------
By Lesson 5, the dashboard already has:
- core operational views
- explainability views
- safe control inputs

Now the learner is ready to add optional secondary views for:
- signal replay
- historical event review
- trade audit
- debugging views

These are useful once the core dashboard already works.
That is why they belong in the extension lane rather than the main road.

WHAT THIS FILE BUILDS
---------------------
1) Signal replay view
2) Historical event review view
3) Trade audit view
4) Debugging view
5) Basic filters and selectors
6) Clean separation from the main dashboard

HOW THIS FITS THE ARCHITECTURE
------------------------------
These views sit in the dashboard layer, but they are downstream of:
- signal history
- event logs
- trade records
- control state
- debugging / warning history

CRITICAL LESSON RULE
--------------------
The main dashboard is for NOW.
Replay and audit views are for THEN.

WHAT PROBLEM THIS PREVENTS
--------------------------
Without replay and audit views:
- signal history becomes hard to inspect
- event chains are harder to reconstruct
- trade review becomes slower
- debugging becomes more manual
- the dashboard stays shallow over time

This file prevents that by adding structured historical review views.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from typing import List, Dict

import pandas as pd
import streamlit as st


# ============================================================
# DATA OBJECTS
# ============================================================
# These structures define the kinds of historical objects the
# replay and audit layer should display.
#
# This matters because replay, audit, and debugging are related,
# but they are not the same job.
# ============================================================

@dataclass
class ReplaySignalRow:
    """
    One historical signal record.

    WHY THIS EXISTS
    ---------------
    Signal replay should let the operator step back through
    earlier signal states and see what the system believed
    at those moments.
    """
    replay_id: str
    timestamp_utc: str
    symbol: str
    signal_state: str
    side: str
    context_note: str
    downstream_outcome: str


@dataclass
class HistoricalEventRow:
    """
    One event in the historical event review view.

    WHY THIS EXISTS
    ---------------
    Event review should reconstruct the sequence of the system,
    not just show a single isolated action.
    """
    event_id: str
    timestamp_utc: str
    layer: str
    event_type: str
    severity: str
    message: str


@dataclass
class TradeAuditRow:
    """
    One trade audit record.

    WHY THIS EXISTS
    ---------------
    A trade audit is stronger than a plain trade log because it
    shows accountability and traceability, not just a fill row.
    """
    trade_id: str
    timestamp_utc: str
    symbol: str
    side: str
    quantity: int
    entry_price: float
    exit_price: float
    pnl: float
    signal_link: str
    risk_link: str
    audit_note: str


@dataclass
class DebugRow:
    """
    One debugging record.

    WHY THIS EXISTS
    ---------------
    Debugging views are useful for diagnosis, but should remain
    in the optional review lane rather than on the front page.
    """
    debug_id: str
    timestamp_utc: str
    category: str
    severity: str
    issue: str
    resolution_note: str


# ============================================================
# MOCK DATA BUILDERS
# ============================================================
# In a real system, these rows would come from stored logs,
# signal history, trade records, and error/event stores.
#
# For this teaching lesson, we create a coherent mock history.
# ============================================================

def build_signal_replay_rows() -> List[ReplaySignalRow]:
    now = datetime.now(timezone.utc)

    return [
        ReplaySignalRow(
            replay_id="REP-1001",
            timestamp_utc=(now - timedelta(minutes=58)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            signal_state="LONG_SETUP",
            side="BUY",
            context_note="Upward brick sequence with improving momentum context.",
            downstream_outcome="Risk approved; later filled."
        ),
        ReplaySignalRow(
            replay_id="REP-1002",
            timestamp_utc=(now - timedelta(minutes=41)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            signal_state="SHORT_SETUP",
            side="SELL",
            context_note="Short bias emerged, but volatility context became more aggressive.",
            downstream_outcome="Risk reduced size before execution."
        ),
        ReplaySignalRow(
            replay_id="REP-1003",
            timestamp_utc=(now - timedelta(minutes=19)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            signal_state="LONG_TRIGGERED",
            side="BUY",
            context_note="Trend and momentum aligned cleanly.",
            downstream_outcome="Approved and filled."
        ),
        ReplaySignalRow(
            replay_id="REP-1004",
            timestamp_utc=(now - timedelta(minutes=7)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            signal_state="LONG_TRIGGERED",
            side="BUY",
            context_note="Signal valid, but account state had deteriorated.",
            downstream_outcome="Blocked by daily loss constraint."
        ),
    ]


def build_historical_event_rows() -> List[HistoricalEventRow]:
    now = datetime.now(timezone.utc)

    return [
        HistoricalEventRow("EV-2001", (now - timedelta(minutes=62)).strftime("%Y-%m-%d %H:%M:%S UTC"), "DATA", "BAR_ACCEPTED", "INFO", "Latest 1-minute bar accepted into the data pipeline."),
        HistoricalEventRow("EV-2002", (now - timedelta(minutes=60)).strftime("%Y-%m-%d %H:%M:%S UTC"), "BRICKS", "BRICK_CONFIRMED", "INFO", "Confirmed UP brick created."),
        HistoricalEventRow("EV-2003", (now - timedelta(minutes=58)).strftime("%Y-%m-%d %H:%M:%S UTC"), "SIGNALS", "LONG_SETUP", "INFO", "Long setup emitted by reference strategy."),
        HistoricalEventRow("EV-2004", (now - timedelta(minutes=57)).strftime("%Y-%m-%d %H:%M:%S UTC"), "RISK", "RISK_APPROVED", "INFO", "Requested size approved."),
        HistoricalEventRow("EV-2005", (now - timedelta(minutes=56)).strftime("%Y-%m-%d %H:%M:%S UTC"), "EXECUTION", "ORDER_FILLED", "INFO", "Paper order filled."),
        HistoricalEventRow("EV-2006", (now - timedelta(minutes=43)).strftime("%Y-%m-%d %H:%M:%S UTC"), "SIGNALS", "SHORT_SETUP", "INFO", "Short setup emitted."),
        HistoricalEventRow("EV-2007", (now - timedelta(minutes=42)).strftime("%Y-%m-%d %H:%M:%S UTC"), "RISK", "RISK_REDUCED", "WARNING", "Requested size clipped due to exposure usage."),
        HistoricalEventRow("EV-2008", (now - timedelta(minutes=41)).strftime("%Y-%m-%d %H:%M:%S UTC"), "EXECUTION", "ORDER_FILLED", "INFO", "Reduced-size paper order filled."),
        HistoricalEventRow("EV-2009", (now - timedelta(minutes=8)).strftime("%Y-%m-%d %H:%M:%S UTC"), "SIGNALS", "LONG_TRIGGERED", "INFO", "Long trigger emitted."),
        HistoricalEventRow("EV-2010", (now - timedelta(minutes=7)).strftime("%Y-%m-%d %H:%M:%S UTC"), "RISK", "RISK_BLOCKED", "CRITICAL", "Trade blocked because daily loss limit had been breached."),
        HistoricalEventRow("EV-2011", (now - timedelta(minutes=6)).strftime("%Y-%m-%d %H:%M:%S UTC"), "DASHBOARD", "CONTROL_EVENT", "INFO", "Operator paused trading after reviewing block condition."),
        HistoricalEventRow("EV-2012", (now - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S UTC"), "STATE", "SNAPSHOT_REFRESH", "INFO", "Dashboard state refresh completed."),
    ]


def build_trade_audit_rows() -> List[TradeAuditRow]:
    now = datetime.now(timezone.utc)

    return [
        TradeAuditRow(
            trade_id="TR-3001",
            timestamp_utc=(now - timedelta(minutes=55)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            side="BUY",
            quantity=2,
            entry_price=5302.25,
            exit_price=5308.50,
            pnl=62.50,
            signal_link="REP-1001",
            risk_link="RISK_APPROVED",
            audit_note="Clean continuation long. Full size allowed. Exit handled normally."
        ),
        TradeAuditRow(
            trade_id="TR-3002",
            timestamp_utc=(now - timedelta(minutes=39)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            side="SELL",
            quantity=1,
            entry_price=5307.75,
            exit_price=5304.75,
            pnl=15.00,
            signal_link="REP-1002",
            risk_link="RISK_REDUCED",
            audit_note="Trade valid, but size was clipped before execution."
        ),
        TradeAuditRow(
            trade_id="TR-3003",
            timestamp_utc=(now - timedelta(minutes=17)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            side="BUY",
            quantity=2,
            entry_price=5310.25,
            exit_price=5314.25,
            pnl=40.00,
            signal_link="REP-1003",
            risk_link="RISK_APPROVED",
            audit_note="Strong aligned long signal. Standard paper fill path."
        ),
    ]


def build_debug_rows() -> List[DebugRow]:
    now = datetime.now(timezone.utc)

    return [
        DebugRow(
            debug_id="DBG-4001",
            timestamp_utc=(now - timedelta(minutes=46)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            category="EXECUTION_STATE",
            severity="WARNING",
            issue="Order lifecycle experienced a delayed acknowledgement event.",
            resolution_note="Resolved internally through state reconciliation."
        ),
        DebugRow(
            debug_id="DBG-4002",
            timestamp_utc=(now - timedelta(minutes=27)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            category="FEED_STALENESS",
            severity="WARNING",
            issue="Feed heartbeat briefly approached stale threshold.",
            resolution_note="Heartbeat recovered before execution pause was required."
        ),
        DebugRow(
            debug_id="DBG-4003",
            timestamp_utc=(now - timedelta(minutes=7)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            category="RISK_LIMIT",
            severity="CRITICAL",
            issue="Daily loss limit blocked a fresh long signal.",
            resolution_note="Correct behaviour. No execution action occurred."
        ),
        DebugRow(
            debug_id="DBG-4004",
            timestamp_utc=(now - timedelta(minutes=6)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            category="CONTROL_EVENT",
            severity="INFO",
            issue="Operator pause request applied after limit breach review.",
            resolution_note="Trading paused while keeping dashboard visibility active."
        ),
    ]


# ============================================================
# DATAFRAME HELPERS
# ============================================================

def to_df(rows: List[object]) -> pd.DataFrame:
    """
    Convert dataclass rows into a dataframe.

    WHY THIS EXISTS
    ---------------
    This keeps the Streamlit rendering layer clean and consistent.
    """
    return pd.DataFrame([asdict(row) for row in rows])


# ============================================================
# FILTER HELPERS
# ============================================================

def filter_events_by_layer(df: pd.DataFrame, selected_layers: List[str]) -> pd.DataFrame:
    """
    Filter event history by layer.

    WHY THIS EXISTS
    ---------------
    Event review gets more useful when the operator can isolate
    parts of the system sequence cleanly.
    """
    if not selected_layers:
        return df
    return df[df["layer"].isin(selected_layers)].reset_index(drop=True)


def filter_debug_by_severity(df: pd.DataFrame, selected_severity: List[str]) -> pd.DataFrame:
    """
    Filter debugging rows by severity.

    WHY THIS EXISTS
    ---------------
    Operators may want to focus on only the most important items.
    """
    if not selected_severity:
        return df
    return df[df["severity"].isin(selected_severity)].reset_index(drop=True)


# ============================================================
# DISPLAY HELPERS
# ============================================================

def render_replay_selector(replay_df: pd.DataFrame) -> str:
    """
    Let the operator choose one replay signal row for deeper review.

    WHY THIS EXISTS
    ---------------
    Replay is easier to understand when the operator can step
    into one specific historical signal cleanly.
    """
    st.subheader("Signal Replay")

    label_map = {
        row["replay_id"]: (
            f"{row['replay_id']} | {row['timestamp_utc']} | "
            f"{row['symbol']} | {row['signal_state']} | {row['downstream_outcome']}"
        )
        for _, row in replay_df.iterrows()
    }

    selected_id = st.selectbox(
        "Choose a replay signal",
        options=list(label_map.keys()),
        format_func=lambda x: label_map[x],
    )

    return selected_id


def render_replay_detail(selected_row: pd.Series) -> None:
    """
    Render the chosen replay signal.

    WHY THIS EXISTS
    ---------------
    This view shows the operator how signal replay should tell a
    readable historical story rather than just dumping rows.
    """
    st.write(f"**Replay ID**: {selected_row['replay_id']}")
    st.write(f"**Time**: {selected_row['timestamp_utc']}")
    st.write(f"**Symbol**: {selected_row['symbol']}")
    st.write(f"**Signal State**: {selected_row['signal_state']}")
    st.write(f"**Side**: {selected_row['side']}")
    st.write(f"**Context Note**: {selected_row['context_note']}")
    st.write(f"**Downstream Outcome**: {selected_row['downstream_outcome']}")


def render_event_review(event_df: pd.DataFrame) -> None:
    """
    Render the historical event review table.

    WHY THIS EXISTS
    ---------------
    Event review should reconstruct the sequence of the machine.
    """
    st.subheader("Historical Event Review")
    all_layers = sorted(event_df["layer"].unique().tolist())

    selected_layers = st.multiselect(
        "Filter by layer",
        options=all_layers,
        default=all_layers,
    )

    filtered_df = filter_events_by_layer(event_df, selected_layers)
    st.dataframe(filtered_df, width="stretch", height=260)

    st.caption(
        "This view is for reconstructing sequence: what happened first, what followed, and which layer it came from."
    )


def render_trade_audit(trade_df: pd.DataFrame) -> None:
    """
    Render the trade audit view.

    WHY THIS EXISTS
    ---------------
    This is stronger than a basic trade log because it includes
    traceability back to signal and risk.
    """
    st.subheader("Trade Audit")

    selected_trade = st.selectbox(
        "Choose a trade to inspect",
        options=trade_df["trade_id"].tolist(),
    )

    selected_row = trade_df[trade_df["trade_id"] == selected_trade].iloc[0]

    c1, c2, c3 = st.columns(3)
    c1.metric("Trade ID", selected_row["trade_id"])
    c2.metric("Side", selected_row["side"])
    c3.metric("P&L", f"{selected_row['pnl']:.2f}")

    st.write(f"**Time**: {selected_row['timestamp_utc']}")
    st.write(f"**Symbol**: {selected_row['symbol']}")
    st.write(f"**Quantity**: {selected_row['quantity']}")
    st.write(f"**Entry Price**: {selected_row['entry_price']:.2f}")
    st.write(f"**Exit Price**: {selected_row['exit_price']:.2f}")
    st.write(f"**Signal Link**: {selected_row['signal_link']}")
    st.write(f"**Risk Link**: {selected_row['risk_link']}")
    st.write(f"**Audit Note**: {selected_row['audit_note']}")

    st.markdown("**Full Trade Audit Table**")
    st.dataframe(trade_df, width="stretch", height=220)


def render_debug_view(debug_df: pd.DataFrame) -> None:
    """
    Render the debugging view.

    WHY THIS EXISTS
    ---------------
    Debugging is useful, but belongs on a secondary view rather than
    the main dashboard.
    """
    st.subheader("Debugging Views")

    all_severity = sorted(debug_df["severity"].unique().tolist())

    selected_severity = st.multiselect(
        "Filter by severity",
        options=all_severity,
        default=all_severity,
    )

    filtered_df = filter_debug_by_severity(debug_df, selected_severity)
    st.dataframe(filtered_df, width="stretch", height=240)

    st.caption(
        "This view is for diagnosis. It should help explain abnormal or notable conditions without cluttering the main dashboard."
    )


def render_why_this_view_exists() -> None:
    """
    Render the lesson rule that these are secondary views.

    WHY THIS EXISTS
    ---------------
    The student should not forget that replay and audit are useful
    because the core dashboard already exists and works.
    """
    st.subheader("Why These Views Sit Outside the Main Dashboard")
    st.markdown(
        """
        These pages exist because the core dashboard is already doing its main job.

        The front page is for:
        - current health
        - current structure
        - current signal state
        - current risk and exposure
        - recent action

        Replay and audit views are for:
        - historical inspection
        - accountability
        - traceability
        - debugging and diagnosis

        That is why they belong in the extension lane rather than on the front page.
        """
    )


# ============================================================
# MAIN STREAMLIT APP
# ============================================================

def main() -> None:
    st.set_page_config(
        page_title="Module 8 - Lesson 5 - Replay and Audit Views",
        layout="wide"
    )

    st.title("Module 8 - Lesson 5 - Add Optional Replay and Audit Views")
    st.caption(
        "Controlled extension views for historical review, audit, and debugging."
    )

    # --------------------------------------------------------
    # Build reference historical data
    # --------------------------------------------------------
    replay_df = to_df(build_signal_replay_rows())
    event_df = to_df(build_historical_event_rows())
    trade_df = to_df(build_trade_audit_rows())
    debug_df = to_df(build_debug_rows())

    # --------------------------------------------------------
    # Top lesson framing
    # --------------------------------------------------------
    render_why_this_view_exists()

    st.divider()

    # --------------------------------------------------------
    # Replay view
    # --------------------------------------------------------
    selected_replay_id = render_replay_selector(replay_df)
    selected_replay_row = replay_df[replay_df["replay_id"] == selected_replay_id].iloc[0]
    render_replay_detail(selected_replay_row)

    st.divider()

    # --------------------------------------------------------
    # Event review + trade audit
    # --------------------------------------------------------
    left, right = st.columns(2)

    with left:
        render_event_review(event_df)

    with right:
        render_trade_audit(trade_df)

    st.divider()

    # --------------------------------------------------------
    # Debugging view
    # --------------------------------------------------------
    render_debug_view(debug_df)

    st.info(
        "Lesson 5 boundary: replay, audit, and debugging views are useful extensions once the core dashboard already works. "
        "They should deepen review, not bloat the front page."
    )


if __name__ == "__main__":
    main()