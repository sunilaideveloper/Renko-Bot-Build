# module8_lesson2_core_views_dashboard.py

"""
MODULE 8 - LESSON 2
Build the Core Views

PURPOSE
-------
This file builds the reference main dashboard for Module 8.

It is NOT the full dashboard product.
It is the core operator screen.

WHY THIS FILE EXISTS
--------------------
Lesson 1 defined what the dashboard is for:
- visibility first
- controls second
- architecture reflected visually
- operator understanding before UI polish

Lesson 2 now builds the actual core views that belong on the main dashboard.

WHAT THIS FILE BUILDS
---------------------
1) System status view
2) Renko / brick view
3) Signal feed
4) Position view
5) P&L summary
6) Risk meter
7) Trade log
8) A simple inclusion rule showing what belongs on the main dashboard

HOW THIS FITS THE ARCHITECTURE
------------------------------
The dashboard sits downstream of the machine.

It should display state from:
- status / health
- Renko structure
- signals
- risk
- execution / position state
- recent trade activity

CRITICAL LESSON RULE
--------------------
The main dashboard should show what matters RIGHT NOW.

That means:
- current health
- current structure
- current signal
- current exposure
- current P&L
- recent action

It should NOT try to show every advanced detail at once.

WHAT PROBLEM THIS PREVENTS
--------------------------
Without this discipline, students often build dashboards that are:
- cluttered
- hard to read
- full of low-value widgets
- weak at showing current operational reality

This file prevents that by building the reference core screen first.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone, timedelta
from typing import List, Dict
import random

import pandas as pd
import streamlit as st
import altair as alt


# ============================================================
# DATA OBJECTS
# ============================================================
# These structures define the information that belongs on the
# reference main dashboard.
#
# This matters because the dashboard should reflect architecture,
# not random visual taste.
# ============================================================

@dataclass
class SystemStatus:
    """
    High-level machine readiness view.

    WHY THIS EXISTS
    ---------------
    This is the first thing the operator should see.

    It answers:
    - is the bot alive?
    - what mode is active?
    - what symbol is active?
    - is the feed healthy?
    - is execution able to act?
    """
    bot_name: str
    mode: str
    symbol: str
    feed_status: str
    execution_status: str
    risk_status: str
    last_update_utc: str
    notes: str


@dataclass
class SignalRow:
    """
    One recent signal event for the signal feed.

    WHY THIS EXISTS
    ---------------
    The operator should be able to see recent strategy intent
    without reading internal logs or code.
    """
    timestamp_utc: str
    symbol: str
    signal_state: str
    side: str
    confidence_note: str
    reason: str


@dataclass
class PositionRow:
    """
    Current position state.

    WHY THIS EXISTS
    ---------------
    The operator needs an immediate answer to:
    - what is open?
    - in what size?
    - at what price?
    """
    symbol: str
    side: str
    quantity: int
    average_entry_price: float
    current_price: float
    unrealized_pnl: float


@dataclass
class PnLSummary:
    """
    Session P&L summary.

    WHY THIS EXISTS
    ---------------
    This gives the operator the current economic picture,
    not just raw order state.
    """
    realized_pnl_today: float
    unrealized_pnl_open: float
    gross_pnl_today: float
    wins_today: int
    losses_today: int


@dataclass
class RiskMeter:
    """
    Current risk state summary.

    WHY THIS EXISTS
    ---------------
    Signal intent is not enough.
    The dashboard should show whether the machine is:
    - healthy
    - constrained
    - blocked

    It should also show how close the bot is to important limits.
    """
    verdict: str
    daily_loss_used_pct: float
    exposure_used_pct: float
    concentration_used_pct: float
    summary_note: str


@dataclass
class TradeLogRow:
    """
    One recent trade / execution row.

    WHY THIS EXISTS
    ---------------
    The operator needs recent action visibility on the main screen.
    """
    timestamp_utc: str
    symbol: str
    side: str
    quantity: int
    fill_price: float
    order_state: str
    pnl_effect: float
    note: str


@dataclass
class DashboardInclusionRule:
    """
    One simple rule explaining whether something belongs on the
    main dashboard or should be moved elsewhere.

    WHY THIS EXISTS
    ---------------
    Lesson 2 explicitly includes deciding what belongs on the
    main dashboard and what does not.
    """
    item_name: str
    main_dashboard: str
    reason: str
    better_home_if_not_main: str


# ============================================================
# MOCK DATA BUILDERS
# ============================================================
# In the real bot, these values would come from live state,
# logs, and the system's current objects.
#
# For teaching, we create a realistic static example.
# ============================================================

def build_system_status() -> SystemStatus:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return SystemStatus(
        bot_name="RENKO BOT BUILD - Reference Dashboard",
        mode="PaperSim / Read-First Main Dashboard",
        symbol="MES",
        feed_status="HEALTHY",
        execution_status="RUNNING",
        risk_status="APPROVED_TO_ACT",
        last_update_utc=now,
        notes="Reference main dashboard showing core views only."
    )


def build_demo_renko_directions(num_bricks: int = 36) -> List[int]:
    """
    Build a readable demo direction sequence.

    WHY THIS EXISTS
    ---------------
    We want the lesson chart to show:
    - continuation
    - reversal
    - continuation after reversal

    A static direction sequence is fine for teaching so long as the
    actual brick construction is done properly.
    """
    base_sequence = [
        1, 1, 1, 1,
        -1, -1, -1,
        1, 1, 1, 1,
        -1, -1,
        1, 1, 1, 1, 1,
        -1, -1, -1,
        1, 1, 1,
        -1, -1,
        1, 1, 1, 1,
        -1, -1,
        1, 1, 1
    ]

    if len(base_sequence) >= num_bricks:
        return base_sequence[:num_bricks]

    out = []
    while len(out) < num_bricks:
        out.extend(base_sequence)

    return out[:num_bricks]


def build_brick_dataframe(num_bricks: int = 36) -> pd.DataFrame:
    """
    Build a small brick-history dataframe for the Renko / brick view.

    WHY THIS EXISTS
    ---------------
    The main dashboard should show structural market context.
    A brick chart is a direct way to do that.

    We intentionally keep this clean and lightweight for Lesson 2.

    IMPORTANT VISUAL RULE
    ---------------------
    These bricks are built using actual Renko-style body construction:
    - continuation bricks open from the prior close
    - reversal bricks do NOT just sit directly next to the prior brick
    - reversal uses a 2-brick move threshold in construction logic
    - this creates the expected diagonal / 45-degree Renko look
    """
    base_time = datetime.now(timezone.utc) - timedelta(minutes=num_bricks)
    brick_size = 6.0
    reversal_bricks = 2
    start_price = 5296.0

    directions = build_demo_renko_directions(num_bricks=num_bricks)

    rows = []

    prev_close = start_price
    prev_direction = None

    for i, direction in enumerate(directions):
        if i == 0:
            open_price = start_price
            close_price = open_price + (brick_size * direction)
        else:
            if direction == prev_direction:
                # ----------------------------------------------------
                # CONTINUATION CONSTRUCTION
                # ----------------------------------------------------
                # New brick starts from the previous close and moves one
                # full brick in the same direction.
                # ----------------------------------------------------
                open_price = prev_close
                close_price = open_price + (brick_size * direction)
            else:
                # ----------------------------------------------------
                # REVERSAL CONSTRUCTION
                # ----------------------------------------------------
                # A Renko reversal is not just "flip direction and draw
                # the next brick from the same close".
                #
                # With a 2-brick reversal requirement:
                # - the first reversal brick effectively opens one brick
                #   back from the prior close
                # - and closes one more brick beyond that
                #
                # This creates the expected diagonal offset and avoids
                # fake side-by-side bars pretending to be Renko.
                # ----------------------------------------------------
                open_price = prev_close + (brick_size * direction)
                close_price = open_price + (brick_size * direction)

            high_price = max(open_price, close_price)
            low_price = min(open_price, close_price)

        if i == 0:
            high_price = max(open_price, close_price)
            low_price = min(open_price, close_price)

        rows.append(
            {
                "brick_index": i,
                "timestamp_utc": (base_time + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S"),
                "open": float(open_price),
                "close": float(close_price),
                "high": float(high_price),
                "low": float(low_price),
                "direction": "UP" if direction > 0 else "DOWN",
            }
        )

        prev_close = close_price
        prev_direction = direction

    df = pd.DataFrame(rows)

    # --------------------------------------------------------
    # Explicit body fields
    # --------------------------------------------------------
    # WHY THIS EXISTS
    # ---------------
    # For Renko, the body is the important visual object.
    # We explicitly define body bounds for robust Altair drawing.
    # --------------------------------------------------------
    df["body_low"] = df[["open", "close"]].min(axis=1)
    df["body_high"] = df[["open", "close"]].max(axis=1)

    # --------------------------------------------------------
    # Explicit x spans
    # --------------------------------------------------------
    # WHY THIS EXISTS
    # ---------------
    # Using x/x2 with mark_rect is more reliable than trying to fake
    # bricks with mark_bar from low to high.
    # --------------------------------------------------------
    df["x_left"] = df["brick_index"].astype(float)
    df["x_right"] = df["brick_index"].astype(float) + 0.92
    df["x_mid"] = (df["x_left"] + df["x_right"]) / 2.0

    return df


def build_signal_feed() -> pd.DataFrame:
    """
    Build recent signal history.

    WHY THIS EXISTS
    ---------------
    The main dashboard should show recent strategy intent, not just
    current position and P&L.
    """
    now = datetime.now(timezone.utc)
    rows = [
        SignalRow(
            timestamp_utc=(now - timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            signal_state="LONG_SETUP",
            side="BUY",
            confidence_note="Aligned",
            reason="Trend bias up, momentum improving."
        ),
        SignalRow(
            timestamp_utc=(now - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            signal_state="LONG_TRIGGERED",
            side="BUY",
            confidence_note="Strong",
            reason="Confirmed brick continuation with feature alignment."
        ),
        SignalRow(
            timestamp_utc=(now - timedelta(minutes=4)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            signal_state="LONG_ACTIVE",
            side="BUY",
            confidence_note="Normal",
            reason="Position still valid under current signal state."
        ),
    ]
    return pd.DataFrame([asdict(row) for row in rows])


def build_position_view() -> pd.DataFrame:
    """
    Build current position table.
    """
    rows = [
        PositionRow(
            symbol="MES",
            side="LONG",
            quantity=2,
            average_entry_price=5308.25,
            current_price=5314.25,
            unrealized_pnl=60.00
        )
    ]
    return pd.DataFrame([asdict(row) for row in rows])


def build_pnl_summary() -> PnLSummary:
    """
    Build session P&L summary.
    """
    realized = 185.50
    unrealized = 60.00
    return PnLSummary(
        realized_pnl_today=realized,
        unrealized_pnl_open=unrealized,
        gross_pnl_today=realized + unrealized,
        wins_today=3,
        losses_today=1
    )


def build_risk_meter() -> RiskMeter:
    """
    Build current risk usage summary.

    We express these as percentages of limit usage so the operator can
    quickly see whether the bot is comfortable or constrained.
    """
    return RiskMeter(
        verdict="APPROVED",
        daily_loss_used_pct=21.0,
        exposure_used_pct=38.0,
        concentration_used_pct=42.0,
        summary_note="Within limits. Risk layer is allowing action without clipping."
    )


def build_trade_log() -> pd.DataFrame:
    """
    Build recent trade / execution history for the main dashboard.

    WHY THIS EXISTS
    ---------------
    The main dashboard should show recent action clearly.
    It should not require the operator to open a deep audit page for
    basic recent trade visibility.
    """
    now = datetime.now(timezone.utc)
    rows = [
        TradeLogRow(
            timestamp_utc=(now - timedelta(minutes=42)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            side="BUY",
            quantity=1,
            fill_price=5296.25,
            order_state="FILLED",
            pnl_effect=75.00,
            note="Paper fill closed prior trend continuation trade."
        ),
        TradeLogRow(
            timestamp_utc=(now - timedelta(minutes=26)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            side="SELL",
            quantity=1,
            fill_price=5301.00,
            order_state="FILLED",
            pnl_effect=-24.50,
            note="Stop-out on failed short continuation."
        ),
        TradeLogRow(
            timestamp_utc=(now - timedelta(minutes=9)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            side="BUY",
            quantity=2,
            fill_price=5308.25,
            order_state="FILLED",
            pnl_effect=0.00,
            note="Current open long established."
        ),
    ]
    return pd.DataFrame([asdict(row) for row in rows])


def build_inclusion_rules() -> pd.DataFrame:
    """
    Build the main-dashboard inclusion rules.

    WHY THIS EXISTS
    ---------------
    Lesson 2 explicitly teaches how to decide what belongs on the main
    dashboard and what does not.
    """
    rows = [
        DashboardInclusionRule(
            item_name="System health / status",
            main_dashboard="YES",
            reason="Operator needs it immediately to judge whether the machine is healthy and readable.",
            better_home_if_not_main="-"
        ),
        DashboardInclusionRule(
            item_name="Renko / brick structure view",
            main_dashboard="YES",
            reason="Operator needs market structure context to interpret signals and positions.",
            better_home_if_not_main="-"
        ),
        DashboardInclusionRule(
            item_name="Latest signal feed",
            main_dashboard="YES",
            reason="Shows current strategy intent and recent decision state.",
            better_home_if_not_main="-"
        ),
        DashboardInclusionRule(
            item_name="Current positions and P&L",
            main_dashboard="YES",
            reason="Current exposure and economic effect belong on the main screen.",
            better_home_if_not_main="-"
        ),
        DashboardInclusionRule(
            item_name="Risk usage summary",
            main_dashboard="YES",
            reason="Operator needs to know whether the bot is healthy, constrained, or near limits.",
            better_home_if_not_main="-"
        ),
        DashboardInclusionRule(
            item_name="Recent trade log",
            main_dashboard="YES",
            reason="Recent action visibility is part of normal operation.",
            better_home_if_not_main="-"
        ),
        DashboardInclusionRule(
            item_name="Full feature-by-feature explainability grid",
            main_dashboard="NO",
            reason="Too detailed for the front page. Better used when diagnosing or explaining decisions.",
            better_home_if_not_main="Explainability page"
        ),
        DashboardInclusionRule(
            item_name="Historical replay controls",
            main_dashboard="NO",
            reason="Useful, but not part of the default normal-use main view.",
            better_home_if_not_main="Replay / audit page"
        ),
        DashboardInclusionRule(
            item_name="Deep debug / raw event diagnostics",
            main_dashboard="NO",
            reason="Important, but too forensic for the main dashboard.",
            better_home_if_not_main="Debug / audit page"
        ),
    ]
    return pd.DataFrame([asdict(row) for row in rows])


# ============================================================
# DISPLAY HELPERS
# ============================================================

def render_system_status(status: SystemStatus) -> None:
    """
    Render the system status row and summary.

    WHY THIS EXISTS
    ---------------
    The top of the dashboard should answer the operator's first
    question: "Is the machine healthy right now?"
    """
    st.subheader("System Status")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Feed", status.feed_status)
    col2.metric("Execution", status.execution_status)
    col3.metric("Risk", status.risk_status)
    col4.metric("Symbol", status.symbol)

    st.write(f"**Bot Name**: {status.bot_name}")
    st.write(f"**Mode**: {status.mode}")
    st.write(f"**Last Update**: {status.last_update_utc}")
    st.write(f"**Notes**: {status.notes}")


def render_brick_view(bricks_df: pd.DataFrame) -> None:
    """
    Render the Renko / brick chart.

    WHY THIS EXISTS
    ---------------
    The dashboard should show the structural market picture that the
    bot is actually responding to.

    We use a clean Renko-body rendering here rather than trying to
    fake bricks with standard vertical bars.

    IMPORTANT FIX
    -------------
    The original version came back looking empty because the chart
    construction was weak for what we are actually trying to display.

    This version fixes that by:
    - drawing explicit brick rectangles
    - using body_low / body_high directly
    - forcing a non-zero y-scale
    - using quantitative x / x2 spans
    - coloring UP green and DOWN red
    """
    st.subheader("Renko / Brick View")

    if bricks_df.empty:
        st.warning("Brick dataframe is empty, so there is nothing to render.")
        return

    plot_df = bricks_df.copy()

    price_min = float(plot_df["body_low"].min())
    price_max = float(plot_df["body_high"].max())
    price_padding = max((price_max - price_min) * 0.12, 6.0)

    y_min = price_min - price_padding
    y_max = price_max + price_padding

    # --------------------------------------------------------
    # BRICK BODY LAYER
    # --------------------------------------------------------
    # WHY THIS EXISTS
    # ---------------
    # This is the actual Renko brick object.
    # Each brick is a rectangle with:
    # - x / x2 span
    # - body_low / body_high
    # - explicit UP / DOWN color
    # --------------------------------------------------------
    brick_bodies = (
        alt.Chart(plot_df)
        .mark_rect(stroke="black", strokeWidth=0.6)
        .encode(
            x=alt.X(
                "x_left:Q",
                title="Brick Index",
                scale=alt.Scale(
                    domain=[-0.25, float(plot_df["x_right"].max()) + 0.25],
                    nice=False,
                    zero=False
                ),
                axis=alt.Axis(
                    tickMinStep=1,
                    labelOverlap=False
                )
            ),
            x2="x_right:Q",
            y=alt.Y(
                "body_low:Q",
                title="Price",
                scale=alt.Scale(
                    domain=[y_min, y_max],
                    zero=False,
                    nice=False
                )
            ),
            y2="body_high:Q",
            color=alt.Color(
                "direction:N",
                title="Direction",
                scale=alt.Scale(
                    domain=["DOWN", "UP"],
                    range=["#d62728", "#2ca02c"]
                )
            ),
            tooltip=[
                alt.Tooltip("brick_index:Q", title="Brick", format=".0f"),
                alt.Tooltip("timestamp_utc:N", title="Time"),
                alt.Tooltip("open:Q", title="Open", format=".2f"),
                alt.Tooltip("close:Q", title="Close", format=".2f"),
                alt.Tooltip("direction:N", title="Direction"),
            ]
        )
        .properties(height=320)
    )

    # --------------------------------------------------------
    # OPTIONAL CONNECTOR LAYER
    # --------------------------------------------------------
    # WHY THIS EXISTS
    # ---------------
    # This lightly reinforces the diagonal progression between brick
    # centers so the Renko stepping structure reads more clearly.
    # It is subtle and does not replace the brick bodies.
    # --------------------------------------------------------
    plot_df["center_price"] = (plot_df["body_low"] + plot_df["body_high"]) / 2.0

    connector = (
        alt.Chart(plot_df)
        .mark_line(color="#666666", strokeWidth=1, opacity=0.30)
        .encode(
            x=alt.X("x_mid:Q"),
            y=alt.Y(
                "center_price:Q",
                scale=alt.Scale(
                    domain=[y_min, y_max],
                    zero=False,
                    nice=False
                )
            )
        )
    )

    chart = (connector + brick_bodies).resolve_scale(
        y="shared",
        x="shared"
    )

    st.altair_chart(chart, use_container_width=True)

    latest = bricks_df.iloc[-1]
    st.write(
        f"**Latest Brick**: {latest['direction']} | "
        f"Close = {latest['close']:.2f} | "
        f"Time = {latest['timestamp_utc']} UTC"
    )


def render_signal_feed(signal_df: pd.DataFrame) -> None:
    """
    Render recent signal feed.

    WHY THIS EXISTS
    ---------------
    Signals belong on the main dashboard because the operator should
    see current intent, not just completed trades.
    """
    st.subheader("Signal Feed")
    st.dataframe(signal_df, use_container_width=True, height=220)


def render_position_and_pnl(position_df: pd.DataFrame, pnl: PnLSummary) -> None:
    """
    Render current position state and P&L view.

    WHY THIS EXISTS
    ---------------
    The main dashboard should show:
    - what is open
    - what that exposure is worth
    - what the session has done so far
    """
    left, right = st.columns([2, 1])

    with left:
        st.subheader("Position View")
        st.dataframe(position_df, use_container_width=True, height=160)

    with right:
        st.subheader("P&L")
        st.metric("Realised Today", f"{pnl.realized_pnl_today:.2f}")
        st.metric("Unrealised Open", f"{pnl.unrealized_pnl_open:.2f}")
        st.metric("Gross Today", f"{pnl.gross_pnl_today:.2f}")
        st.write(f"**Wins Today**: {pnl.wins_today}")
        st.write(f"**Losses Today**: {pnl.losses_today}")


def render_risk_meter(risk: RiskMeter) -> None:
    """
    Render the risk view / risk meter.

    WHY THIS EXISTS
    ---------------
    The main dashboard should show whether the bot is near important
    limits, not just whether it currently has a signal.
    """
    st.subheader("Risk Meter")

    st.write(f"**Current Verdict**: {risk.verdict}")
    st.write(f"**Summary**: {risk.summary_note}")

    st.write("**Daily Loss Limit Usage**")
    st.progress(int(risk.daily_loss_used_pct))
    st.caption(f"{risk.daily_loss_used_pct:.1f}% of daily loss limit used")

    st.write("**Exposure Limit Usage**")
    st.progress(int(risk.exposure_used_pct))
    st.caption(f"{risk.exposure_used_pct:.1f}% of exposure limit used")

    st.write("**Concentration Limit Usage**")
    st.progress(int(risk.concentration_used_pct))
    st.caption(f"{risk.concentration_used_pct:.1f}% of concentration limit used")


def render_trade_log(trade_log_df: pd.DataFrame) -> None:
    """
    Render recent trade / execution history.

    WHY THIS EXISTS
    ---------------
    The operator should be able to see recent action without opening a
    separate audit page during normal use.
    """
    st.subheader("Trade Log")
    st.dataframe(trade_log_df, use_container_width=True, height=220)


def render_inclusion_rules(rules_df: pd.DataFrame) -> None:
    """
    Render the lesson's inclusion-rule panel.

    WHY THIS EXISTS
    ---------------
    Lesson 2 is not just about building views.
    It is also about deciding what belongs on the main dashboard.
    """
    st.subheader("What Belongs on the Main Dashboard?")
    st.markdown(
        """
        **Main dashboard rule:** keep items here if they help the operator understand  
        what the bot is doing **right now**, whether it is healthy **right now**,  
        and whether intervention is needed **right now**.
        """
    )
    st.dataframe(rules_df, use_container_width=True, height=290)


# ============================================================
# MAIN STREAMLIT APP
# ============================================================

def main() -> None:
    st.set_page_config(
        page_title="Module 8 - Lesson 2 - Core Views Dashboard",
        layout="wide"
    )

    st.title("Module 8 - Lesson 2 - Build the Core Views")
    st.caption("Reference main dashboard. Read-first, operational, and limited to the core views.")

    # --------------------------------------------------------
    # Build reference state
    # --------------------------------------------------------
    # In the real bot, these would come from live state objects.
    # Here we build a clean reference lesson example.
    # --------------------------------------------------------
    system_status = build_system_status()
    bricks_df = build_brick_dataframe()
    signal_df = build_signal_feed()
    position_df = build_position_view()
    pnl_summary = build_pnl_summary()
    risk_meter = build_risk_meter()
    trade_log_df = build_trade_log()
    inclusion_rules_df = build_inclusion_rules()

    # --------------------------------------------------------
    # Top row: health / readiness
    # --------------------------------------------------------
    render_system_status(system_status)

    st.divider()

    # --------------------------------------------------------
    # Middle row: structure + signal
    # --------------------------------------------------------
    left, right = st.columns([3, 2])

    with left:
        render_brick_view(bricks_df)

    with right:
        render_signal_feed(signal_df)

    st.divider()

    # --------------------------------------------------------
    # Current exposure and session result
    # --------------------------------------------------------
    render_position_and_pnl(position_df, pnl_summary)

    st.divider()

    # --------------------------------------------------------
    # Risk state
    # --------------------------------------------------------
    render_risk_meter(risk_meter)

    st.divider()

    # --------------------------------------------------------
    # Recent action
    # --------------------------------------------------------
    render_trade_log(trade_log_df)

    st.divider()

    # --------------------------------------------------------
    # Lesson rule: what belongs on the main page
    # --------------------------------------------------------
    render_inclusion_rules(inclusion_rules_df)

    st.info(
        "Lesson 2 boundary: this is the reference main dashboard. "
        "Explainability pages, replay views, safe controls, and richer audit panels belong in later lessons."
    )


if __name__ == "__main__":
    main()