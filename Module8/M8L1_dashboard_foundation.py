# module8_lesson1_dashboard_foundation.py

"""
MODULE 8 - LESSON 1
What the Dashboard Actually Does

PURPOSE
-------
This teaching file builds the first dashboard skeleton for Module 8.

It does NOT try to build the full dashboard yet.
It does one job:

show what a read-first operational dashboard is supposed to do.

WHY THIS FILE EXISTS
--------------------
By the time the learner reaches Module 8, the bot already has:
- market structure
- features
- signals
- risk decisions
- execution actions
- position and P&L state
- event history

Without a dashboard, all of that remains hidden or scattered.

This file demonstrates how to make the machine visible to a human operator.

WHAT THIS FILE BUILDS
---------------------
1) A dashboard shell using Streamlit
2) A system status section
3) An architecture map section
4) Signal / risk / execution visibility panels
5) Position and P&L summary panels
6) A recent event feed
7) A short operator-needs checklist

HOW THIS FITS THE ARCHITECTURE
------------------------------
The dashboard is NOT the source of truth.
It is the visible control surface that reads and displays state from:

- logs
- risk
- execution
- portfolio / state

CRITICAL LESSON RULE
--------------------
Visibility first, controls second.

That means this file is intentionally read-first.
It does not expose a load of casual buttons or unsafe controls.
Those belong later and must be tightly bounded.

WHAT PROBLEM THIS PREVENTS
--------------------------
Without a dashboard like this, the learner ends up with:
- a black box bot
- poor visibility into current state
- harder debugging
- harder explanation
- weaker operational trust

This file prevents that by making the bot readable.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Optional

import pandas as pd
import streamlit as st


# ============================================================
# DATA OBJECTS
# ============================================================
# These data structures represent the kinds of information the
# dashboard should display.
#
# This is important for Lesson 1 because the dashboard must
# mirror system architecture rather than invent random UI panels.
# ============================================================

@dataclass
class SystemStatus:
    """
    High-level health and operating state.

    WHY THIS EXISTS
    ---------------
    The operator's first question is usually:
    "Is the bot alive, healthy, and currently able to act?"

    This object answers that question directly.
    """
    bot_name: str
    mode: str
    strategy_name: str
    symbol: str
    feed_status: str
    execution_status: str
    risk_status: str
    last_update_utc: str
    notes: str


@dataclass
class RenkoStatus:
    """
    Summary of current brick / market structure state.

    WHY THIS EXISTS
    ---------------
    Module 8 should eventually show proper Renko / brick views.
    For Lesson 1 we only need enough structure to demonstrate
    that the operator should see the machine's current market
    picture, not just trades and P&L.
    """
    brick_size: float
    last_brick_direction: str
    last_brick_close: float
    last_brick_time_utc: str
    confirmed_bricks_today: int


@dataclass
class SignalStatus:
    """
    Summary of the latest signal decision.

    WHY THIS EXISTS
    ---------------
    A good dashboard should show the latest decision state,
    not force the operator to guess whether the strategy is idle,
    armed, long-biased, short-biased, or inactive.
    """
    signal_state: str
    signal_reason: str
    signal_time_utc: str
    feature_snapshot_note: str


@dataclass
class RiskStatus:
    """
    Summary of the current risk verdict.

    WHY THIS EXISTS
    ---------------
    The operator should see whether the latest signal was:
    - allowed
    - blocked
    - reduced
    - limited

    This prevents the dashboard showing only signal intent
    while hiding whether risk actually allowed action.
    """
    verdict: str
    final_size: int
    requested_size: int
    risk_note: str
    daily_realized_pnl: float


@dataclass
class ExecutionStatus:
    """
    Summary of the latest execution outcome.

    WHY THIS EXISTS
    ---------------
    A signal is not the same as a trade.
    A risk approval is not the same as an order.
    The dashboard should make this action layer visible.
    """
    latest_order_state: str
    execution_mode: str
    last_order_id: str
    last_execution_note: str
    last_execution_time_utc: str


@dataclass
class PositionSnapshot:
    """
    Summary of current open position state.

    WHY THIS EXISTS
    ---------------
    The operator needs an immediate answer to:
    - what am I holding?
    - in what size?
    - at what average price?
    """
    symbol: str
    quantity: int
    average_entry_price: float
    unrealized_pnl: float
    realized_pnl_today: float


@dataclass
class EventItem:
    """
    One recent event for the event feed.

    WHY THIS EXISTS
    ---------------
    The event feed is where the dashboard becomes reviewable.
    It tells the operator what just happened and in what order.
    """
    timestamp_utc: str
    category: str
    severity: str
    message: str
    related_layer: str


# ============================================================
# MOCK STATE BUILDERS
# ============================================================
# These helper functions create a clean sample data set for the
# teaching dashboard.
#
# In a real bot, these would be populated from live state,
# logs, event stores, and execution/risk modules.
# ============================================================

def build_mock_system_status() -> SystemStatus:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return SystemStatus(
        bot_name="RENKO BOT BUILD - Reference Dashboard",
        mode="PaperSim / Read-First Dashboard",
        strategy_name="Reference Renko Trend Strategy",
        symbol="MES",
        feed_status="HEALTHY",
        execution_status="RUNNING",
        risk_status="APPROVED_TO_ACT",
        last_update_utc=now,
        notes="Lesson 1 mock dashboard state. Visibility-first operational surface."
    )


def build_mock_renko_status() -> RenkoStatus:
    return RenkoStatus(
        brick_size=6.0,
        last_brick_direction="UP",
        last_brick_close=5314.25,
        last_brick_time_utc=(datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S UTC"),
        confirmed_bricks_today=47
    )


def build_mock_signal_status() -> SignalStatus:
    return SignalStatus(
        signal_state="LONG_SIGNAL_ACTIVE",
        signal_reason="Trend bias up, stochastic confirmation aligned, no strategy invalidation active.",
        signal_time_utc=(datetime.now(timezone.utc) - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S UTC"),
        feature_snapshot_note="MA bias positive, momentum aligned, volatility normal."
    )


def build_mock_risk_status() -> RiskStatus:
    return RiskStatus(
        verdict="APPROVED",
        final_size=2,
        requested_size=2,
        risk_note="Signal passed daily loss, exposure, and position concentration checks.",
        daily_realized_pnl=185.50
    )


def build_mock_execution_status() -> ExecutionStatus:
    return ExecutionStatus(
        latest_order_state="FILLED",
        execution_mode="PaperSim First",
        last_order_id="ORD-8F2A19B1",
        last_execution_note="Approved decision converted to paper order and filled at model price.",
        last_execution_time_utc=(datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S UTC")
    )


def build_mock_position_snapshot() -> PositionSnapshot:
    return PositionSnapshot(
        symbol="MES",
        quantity=2,
        average_entry_price=5309.50,
        unrealized_pnl=47.50,
        realized_pnl_today=185.50
    )


def build_mock_events() -> List[EventItem]:
    now = datetime.now(timezone.utc)

    return [
        EventItem(
            timestamp_utc=(now - timedelta(minutes=7)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            category="DATA",
            severity="INFO",
            message="Latest 1-minute bar accepted and normalised.",
            related_layer="Data"
        ),
        EventItem(
            timestamp_utc=(now - timedelta(minutes=6)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            category="RENKO",
            severity="INFO",
            message="New confirmed UP brick created.",
            related_layer="Bricks"
        ),
        EventItem(
            timestamp_utc=(now - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            category="SIGNAL",
            severity="INFO",
            message="Long signal emitted by reference strategy.",
            related_layer="Signals"
        ),
        EventItem(
            timestamp_utc=(now - timedelta(minutes=4)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            category="RISK",
            severity="INFO",
            message="Risk verdict APPROVED. Requested size 2 accepted.",
            related_layer="Risk"
        ),
        EventItem(
            timestamp_utc=(now - timedelta(minutes=3)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            category="EXECUTION",
            severity="INFO",
            message="Paper order submitted and acknowledged.",
            related_layer="Execution"
        ),
        EventItem(
            timestamp_utc=(now - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            category="EXECUTION",
            severity="INFO",
            message="Paper order filled. Position state updated.",
            related_layer="Execution"
        ),
        EventItem(
            timestamp_utc=(now - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            category="STATE",
            severity="INFO",
            message="Dashboard state refresh complete.",
            related_layer="State / Dashboard"
        ),
    ]


# ============================================================
# DISPLAY HELPERS
# ============================================================
# These helper functions keep the Streamlit page readable and
# organised.
# ============================================================

def render_key_value_block(title: str, data: Dict[str, object]) -> None:
    """
    Render a simple key-value block.

    WHY THIS EXISTS
    ---------------
    Lesson 1 is about operational clarity.
    Simple labelled blocks are better than flashy widgets at
    this stage because the student should focus on meaning first.
    """
    st.subheader(title)
    for key, value in data.items():
        st.write(f"**{key}**: {value}")


def render_architecture_map() -> None:
    """
    Display the course architecture chain.

    WHY THIS EXISTS
    ---------------
    The dashboard should reflect the system architecture.
    This section makes that principle explicit in the interface.
    """
    st.subheader("Architecture Map")
    st.markdown(
        """
        Data → Bricks → Features → Signals → Risk → Orders → Portfolio / State → Dashboard / Alerts / Reports

        **Lesson 1 rule:** the dashboard should display the machine's structure, not hide it.
        """
    )


def render_operator_needs_checklist() -> None:
    """
    Show the minimum questions the operator should be able to answer.

    WHY THIS EXISTS
    ---------------
    This is the practical definition of dashboard usefulness.
    """
    st.subheader("Operator Needs Checklist")
    st.markdown(
        """
        A useful dashboard should let the operator answer these questions quickly:

        - Is the bot alive and healthy?
        - What market structure is currently active?
        - What is the latest signal or decision state?
        - What did risk say?
        - What did execution do?
        - What position exists right now?
        - What is current P&L?
        - What just happened in the event trail?
        - Does anything require intervention?
        """
    )


def render_event_feed(events: List[EventItem]) -> None:
    """
    Render recent events as a dataframe.

    WHY THIS EXISTS
    ---------------
    The dashboard becomes reviewable when recent actions are visible.
    """
    st.subheader("Recent Event Feed")
    df = pd.DataFrame([asdict(event) for event in events])
    st.dataframe(df, use_container_width=True)


# ============================================================
# MAIN DASHBOARD APP
# ============================================================
# This is the Lesson 1 dashboard skeleton.
# It is deliberately read-first and limited in scope.
# ============================================================

def main() -> None:
    st.set_page_config(
        page_title="Module 8 - Lesson 1 - Dashboard Foundation",
        layout="wide"
    )

    st.title("Module 8 - Lesson 1 - What the Dashboard Actually Does")
    st.caption("Read-first operational dashboard skeleton. Visibility first, controls second.")

    # --------------------------------------------------------
    # Build mock state
    # --------------------------------------------------------
    # In the real bot, this would come from live state objects,
    # risk outputs, execution logs, and portfolio state.
    # --------------------------------------------------------
    system_status = build_mock_system_status()
    renko_status = build_mock_renko_status()
    signal_status = build_mock_signal_status()
    risk_status = build_mock_risk_status()
    execution_status = build_mock_execution_status()
    position_snapshot = build_mock_position_snapshot()
    events = build_mock_events()

    # --------------------------------------------------------
    # Top-level status row
    # --------------------------------------------------------
    # The first screenful should answer:
    # "Is the bot healthy, and what mode is it in?"
    # --------------------------------------------------------
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Feed Status", system_status.feed_status)
    col2.metric("Execution Status", system_status.execution_status)
    col3.metric("Risk Status", system_status.risk_status)
    col4.metric("Mode", system_status.mode)

    st.divider()

    # --------------------------------------------------------
    # Architecture framing row
    # --------------------------------------------------------
    # This reminds the learner that the dashboard is downstream
    # of the whole machine.
    # --------------------------------------------------------
    render_architecture_map()

    st.divider()

    # --------------------------------------------------------
    # System meaning row
    # --------------------------------------------------------
    # These panels show what the operator should be able to read
    # from the dashboard.
    # --------------------------------------------------------
    left, right = st.columns(2)

    with left:
        render_key_value_block("System Status", asdict(system_status))
        render_key_value_block("Renko Status", asdict(renko_status))
        render_key_value_block("Signal Status", asdict(signal_status))

    with right:
        render_key_value_block("Risk Status", asdict(risk_status))
        render_key_value_block("Execution Status", asdict(execution_status))
        render_key_value_block("Position Snapshot", asdict(position_snapshot))

    st.divider()

    # --------------------------------------------------------
    # Event feed
    # --------------------------------------------------------
    # This is where recent machine behaviour becomes reviewable.
    # --------------------------------------------------------
    render_event_feed(events)

    st.divider()

    # --------------------------------------------------------
    # Operator-needs framing
    # --------------------------------------------------------
    # This closes the loop by showing what the dashboard must
    # ultimately help the user understand.
    # --------------------------------------------------------
    render_operator_needs_checklist()

    # --------------------------------------------------------
    # Lesson boundary note
    # --------------------------------------------------------
    # We make the boundary explicit so the student understands
    # this is the dashboard foundation, not the full build.
    # --------------------------------------------------------
    st.info(
        "Lesson 1 boundary: this is a dashboard foundation skeleton. "
        "Core views, explainability views, and safe controls are built in later lessons."
    )


if __name__ == "__main__":
    main()