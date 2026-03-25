# module8_lesson3_make_decisions_explainable.py

"""
MODULE 8 - LESSON 3
Make Decisions Explainable

PURPOSE
-------
This file builds a read-first decision-explainability view for the dashboard.

It does NOT try to build every future debug or replay tool.
It does one job clearly:

show WHY a signal or trade decision happened.

WHY THIS FILE EXISTS
--------------------
By Lesson 2, the learner already has a core dashboard showing:
- system status
- Renko / brick view
- signal feed
- position view
- P&L
- risk meter
- trade log

That is useful, but it still leaves one important gap:

The dashboard may show WHAT happened without showing WHY it happened.

Lesson 3 closes that gap.

WHAT THIS FILE BUILDS
---------------------
1) A decision selector
2) A signal explanation panel
3) A feature snapshot table
4) A context visibility panel
5) A risk verdict panel
6) A decision chain / reasoning timeline
7) A plain-English "why this happened" summary

HOW THIS FITS THE ARCHITECTURE
------------------------------
Data -> Bricks -> Features -> Signals -> Risk -> Orders -> Portfolio / State -> Dashboard / Alerts / Reports

This file sits in the dashboard layer, but it reflects upstream layers:
- feature state
- signal logic
- risk outcome
- market context

CRITICAL LESSON RULE
--------------------
The explainability view should answer:
"Why did this happen?"

not merely:
"What happened?"

WHAT PROBLEM THIS PREVENTS
--------------------------
Without this explainability layer:
- signals feel mysterious
- risk blocks feel arbitrary
- trade decisions are harder to trust
- debugging becomes slower
- the dashboard remains only partly useful

This file prevents that by making the reasoning chain readable.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone, timedelta
from typing import List, Dict

import pandas as pd
import streamlit as st


# ============================================================
# DATA OBJECTS
# ============================================================
# These structures define the pieces of information needed to
# explain one decision properly.
#
# This matters because the dashboard should not just report the
# final output. It should expose the reasoning chain.
# ============================================================

@dataclass
class ExplainableDecision:
    """
    One explainable dashboard decision object.

    WHY THIS EXISTS
    ---------------
    This is the anchor object for the explainability view.

    It should tell the operator:
    - what signal existed
    - what side it implied
    - what final action occurred
    - what short summary explains the outcome
    """
    decision_id: str
    timestamp_utc: str
    symbol: str
    signal_state: str
    side: str
    final_action: str
    why_summary: str


@dataclass
class FeatureSnapshotRow:
    """
    One feature snapshot row.

    WHY THIS EXISTS
    ---------------
    The operator should see what the machine was reading at the
    time of the decision, but only for the features that matter.
    """
    feature_name: str
    feature_value: str
    decision_role: str
    status: str
    note: str


@dataclass
class ContextSnapshot:
    """
    Context around the decision.

    WHY THIS EXISTS
    ---------------
    Explainability is stronger when the surrounding market state is visible,
    not just isolated indicators.
    """
    last_brick_direction: str
    last_brick_close: float
    last_brick_time_utc: str
    recent_structure_note: str
    trend_context: str
    volatility_context: str


@dataclass
class RiskVerdictSnapshot:
    """
    Risk layer output for the decision.

    WHY THIS EXISTS
    ---------------
    A signal does not automatically become a trade.
    The explainability layer must show what risk did.
    """
    verdict: str
    requested_size: int
    final_size: int
    risk_note: str
    block_reason: str


@dataclass
class ReasoningStep:
    """
    One readable step in the decision chain.

    WHY THIS EXISTS
    ---------------
    This makes the sequence readable in plain English:
    - context
    - feature state
    - signal logic
    - risk outcome
    - final action
    """
    step_number: int
    stage: str
    summary: str


# ============================================================
# MOCK DATA BUILDERS
# ============================================================
# In a real bot, these would be built from actual stored feature
# snapshots, signal objects, risk verdicts, and recent state.
#
# For teaching, we create several realistic decisions so the
# learner can inspect different outcomes:
# - approved trade
# - reduced-size trade
# - blocked trade
# ============================================================

def build_decisions() -> List[ExplainableDecision]:
    now = datetime.now(timezone.utc)

    return [
        ExplainableDecision(
            decision_id="DEC-1001",
            timestamp_utc=(now - timedelta(minutes=18)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            signal_state="LONG_TRIGGERED",
            side="BUY",
            final_action="ORDER_FILLED",
            why_summary=(
                "Trend bias was up, stochastic confirmation aligned, context was supportive, "
                "and risk approved the requested size without clipping."
            ),
        ),
        ExplainableDecision(
            decision_id="DEC-1002",
            timestamp_utc=(now - timedelta(minutes=11)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            signal_state="SHORT_TRIGGERED",
            side="SELL",
            final_action="REDUCED_SIZE_ORDER_FILLED",
            why_summary=(
                "Short setup was valid, but exposure usage was already elevated, so risk reduced size "
                "before execution."
            ),
        ),
        ExplainableDecision(
            decision_id="DEC-1003",
            timestamp_utc=(now - timedelta(minutes=4)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            symbol="MES",
            signal_state="LONG_TRIGGERED",
            side="BUY",
            final_action="BLOCKED_BY_RISK",
            why_summary=(
                "Signal logic was valid, but the daily loss constraint had already been breached, "
                "so the trade was blocked before execution."
            ),
        ),
    ]


def build_feature_snapshots() -> Dict[str, List[FeatureSnapshotRow]]:
    return {
        "DEC-1001": [
            FeatureSnapshotRow("MA Bias", "Price > MA Stack", "Trend filter", "PASS", "Trend structure supported long continuation."),
            FeatureSnapshotRow("Stochastic State", "Bull cross above threshold", "Entry confirmation", "PASS", "Momentum confirmation aligned with long entry."),
            FeatureSnapshotRow("ATR Context", "Normal", "Volatility filter", "PASS", "Volatility not elevated enough to veto the setup."),
            FeatureSnapshotRow("Momentum Context", "Positive", "Secondary confirmation", "PASS", "Recent brick progression supported continuation."),
        ],
        "DEC-1002": [
            FeatureSnapshotRow("MA Bias", "Price < MA Stack", "Trend filter", "PASS", "Trend structure supported short continuation."),
            FeatureSnapshotRow("Stochastic State", "Bear cross", "Entry confirmation", "PASS", "Momentum confirmation aligned with short entry."),
            FeatureSnapshotRow("ATR Context", "Moderately high", "Volatility filter", "PASS", "Still acceptable, but more active than normal."),
            FeatureSnapshotRow("Exposure Load", "Already elevated", "Risk context input", "WARN", "This does not invalidate signal logic, but matters to sizing."),
        ],
        "DEC-1003": [
            FeatureSnapshotRow("MA Bias", "Price > MA Stack", "Trend filter", "PASS", "Trend structure supported long continuation."),
            FeatureSnapshotRow("Stochastic State", "Bull cross", "Entry confirmation", "PASS", "Signal logic itself was valid."),
            FeatureSnapshotRow("ATR Context", "Normal", "Volatility filter", "PASS", "No volatility veto applied."),
            FeatureSnapshotRow("Daily Loss State", "Limit breached", "Risk limit input", "FAIL", "Signal is valid, but account-level risk now blocks action."),
        ],
    }


def build_context_snapshots() -> Dict[str, ContextSnapshot]:
    now = datetime.now(timezone.utc)

    return {
        "DEC-1001": ContextSnapshot(
            last_brick_direction="UP",
            last_brick_close=5314.25,
            last_brick_time_utc=(now - timedelta(minutes=18)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            recent_structure_note="Recent confirmed brick sequence showed higher closes and clean continuation structure.",
            trend_context="Bullish trend context",
            volatility_context="Normal volatility context",
        ),
        "DEC-1002": ContextSnapshot(
            last_brick_direction="DOWN",
            last_brick_close=5304.00,
            last_brick_time_utc=(now - timedelta(minutes=11)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            recent_structure_note="Short-side continuation structure existed, but market activity had become more aggressive.",
            trend_context="Bearish trend context",
            volatility_context="Moderately elevated volatility",
        ),
        "DEC-1003": ContextSnapshot(
            last_brick_direction="UP",
            last_brick_close=5310.50,
            last_brick_time_utc=(now - timedelta(minutes=4)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            recent_structure_note="Long-side structural context remained valid, but account state was no longer healthy enough to allow action.",
            trend_context="Bullish trend context",
            volatility_context="Normal volatility context",
        ),
    }


def build_risk_verdicts() -> Dict[str, RiskVerdictSnapshot]:
    return {
        "DEC-1001": RiskVerdictSnapshot(
            verdict="APPROVED",
            requested_size=2,
            final_size=2,
            risk_note="Signal passed daily loss, drawdown, exposure, and concentration checks.",
            block_reason="",
        ),
        "DEC-1002": RiskVerdictSnapshot(
            verdict="REDUCED_SIZE",
            requested_size=3,
            final_size=1,
            risk_note="Signal passed, but open exposure usage required a smaller size.",
            block_reason="",
        ),
        "DEC-1003": RiskVerdictSnapshot(
            verdict="BLOCKED_BY_LIMIT",
            requested_size=2,
            final_size=0,
            risk_note="Daily loss rule prevented new action despite valid signal conditions.",
            block_reason="Daily loss threshold already breached.",
        ),
    }


def build_reasoning_steps() -> Dict[str, List[ReasoningStep]]:
    return {
        "DEC-1001": [
            ReasoningStep(1, "Context", "Recent Renko structure was upward and supportive of long continuation."),
            ReasoningStep(2, "Features", "Trend and momentum features aligned for a long entry."),
            ReasoningStep(3, "Signal", "Strategy emitted LONG_TRIGGERED."),
            ReasoningStep(4, "Risk", "Risk verdict returned APPROVED at full requested size."),
            ReasoningStep(5, "Outcome", "Order was allowed and filled through the PaperSim path."),
        ],
        "DEC-1002": [
            ReasoningStep(1, "Context", "Short-side structure existed, but current activity level was more aggressive."),
            ReasoningStep(2, "Features", "Trend and momentum features aligned for a short entry."),
            ReasoningStep(3, "Signal", "Strategy emitted SHORT_TRIGGERED."),
            ReasoningStep(4, "Risk", "Risk verdict reduced size due to elevated existing exposure."),
            ReasoningStep(5, "Outcome", "Smaller order was allowed and filled."),
        ],
        "DEC-1003": [
            ReasoningStep(1, "Context", "Market structure remained supportive of the long setup."),
            ReasoningStep(2, "Features", "Signal features aligned and would normally allow a long entry."),
            ReasoningStep(3, "Signal", "Strategy emitted LONG_TRIGGERED."),
            ReasoningStep(4, "Risk", "Risk verdict blocked the trade because daily loss limit had been breached."),
            ReasoningStep(5, "Outcome", "No order was sent to execution."),
        ],
    }


# ============================================================
# DISPLAY HELPERS
# ============================================================

def render_decision_picker(decisions_df: pd.DataFrame) -> str:
    """
    Let the operator choose which decision to explain.

    WHY THIS EXISTS
    ---------------
    An explainability view is only useful if the operator can inspect
    a specific signal or trade outcome clearly.
    """
    st.subheader("Recent Explainable Decisions")

    label_map = {
        row["decision_id"]: (
            f"{row['decision_id']} | {row['timestamp_utc']} | "
            f"{row['symbol']} | {row['signal_state']} | {row['final_action']}"
        )
        for _, row in decisions_df.iterrows()
    }

    selected_id = st.selectbox(
        "Choose a decision to explain",
        options=list(label_map.keys()),
        format_func=lambda x: label_map[x],
    )
    return selected_id


def render_signal_explanation(decision: ExplainableDecision) -> None:
    """
    Render the signal explanation summary.

    WHY THIS EXISTS
    ---------------
    The operator should immediately understand:
    - what the signal was
    - what side it implied
    - what final action occurred
    """
    st.subheader("Signal Explanation")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Decision ID", decision.decision_id)
    col2.metric("Signal State", decision.signal_state)
    col3.metric("Side", decision.side)
    col4.metric("Final Action", decision.final_action)

    st.write(f"**Time**: {decision.timestamp_utc}")
    st.write(f"**Symbol**: {decision.symbol}")
    st.write(f"**Why Summary**: {decision.why_summary}")


def render_feature_snapshot_table(feature_rows: List[FeatureSnapshotRow]) -> None:
    """
    Render the feature snapshot table.

    WHY THIS EXISTS
    ---------------
    The explainability layer should show the feature state that
    mattered to the decision, not every raw field in the system.
    """
    st.subheader("Feature Snapshot at Decision Time")
    df = pd.DataFrame([asdict(row) for row in feature_rows])
    st.dataframe(df, width="stretch", height=220)


def render_context_panel(context: ContextSnapshot) -> None:
    """
    Render context visibility.

    WHY THIS EXISTS
    ---------------
    A decision becomes easier to understand when the surrounding
    structural context is visible.
    """
    st.subheader("Context Visibility")

    st.write(f"**Last Brick Direction**: {context.last_brick_direction}")
    st.write(f"**Last Brick Close**: {context.last_brick_close:.2f}")
    st.write(f"**Last Brick Time**: {context.last_brick_time_utc}")
    st.write(f"**Trend Context**: {context.trend_context}")
    st.write(f"**Volatility Context**: {context.volatility_context}")
    st.write(f"**Structure Note**: {context.recent_structure_note}")


def render_risk_verdict_panel(risk: RiskVerdictSnapshot) -> None:
    """
    Render the risk verdict.

    WHY THIS EXISTS
    ---------------
    A valid signal is not the same thing as an allowed trade.
    The operator needs to see what risk did to the signal.
    """
    st.subheader("Risk Verdict")

    col1, col2, col3 = st.columns(3)
    col1.metric("Verdict", risk.verdict)
    col2.metric("Requested Size", risk.requested_size)
    col3.metric("Final Size", risk.final_size)

    st.write(f"**Risk Note**: {risk.risk_note}")

    if risk.block_reason:
        st.write(f"**Block Reason**: {risk.block_reason}")
    else:
        st.write("**Block Reason**: None")


def render_reasoning_chain(steps: List[ReasoningStep]) -> None:
    """
    Render the readable decision chain.

    WHY THIS EXISTS
    ---------------
    This is the plain-English sequence of how the outcome happened.
    """
    st.subheader("Reasoning Chain")

    for step in steps:
        st.markdown(
            f"**Step {step.step_number} — {step.stage}**  \n"
            f"{step.summary}"
        )


def render_why_this_happened_card(decision: ExplainableDecision, risk: RiskVerdictSnapshot) -> None:
    """
    Render a plain-English summary card.

    WHY THIS EXISTS
    ---------------
    Even when structured fields are visible, the dashboard should still
    offer one direct human-readable explanation of the outcome.
    """
    st.subheader("Why This Happened")

    if risk.verdict == "APPROVED":
        summary = (
            "This decision progressed cleanly from signal to risk approval to execution because "
            "the strategy conditions aligned, the contextual picture was supportive, and no risk rule blocked action."
        )
    elif risk.verdict == "REDUCED_SIZE":
        summary = (
            "This decision was valid, but risk did not allow the full requested size. "
            "The machine accepted the setup, then reduced position size before execution."
        )
    else:
        summary = (
            "This decision was structurally valid at the signal level, but account-level risk overruled action. "
            "The dashboard should make that visible so the block does not feel mysterious."
        )

    st.info(summary)
    st.write(f"**Decision Summary**: {decision.why_summary}")


# ============================================================
# MAIN STREAMLIT APP
# ============================================================

def main() -> None:
    st.set_page_config(
        page_title="Module 8 - Lesson 3 - Decision Explainability",
        layout="wide"
    )

    st.title("Module 8 - Lesson 3 - Make Decisions Explainable")
    st.caption("Read-first explainability view. Answer why the machine acted, not just what it did.")

    # --------------------------------------------------------
    # Build reference decision data
    # --------------------------------------------------------
    decisions = build_decisions()
    decisions_df = pd.DataFrame([asdict(d) for d in decisions])

    feature_snapshots = build_feature_snapshots()
    context_snapshots = build_context_snapshots()
    risk_verdicts = build_risk_verdicts()
    reasoning_steps = build_reasoning_steps()

    # --------------------------------------------------------
    # Decision picker
    # --------------------------------------------------------
    selected_decision_id = render_decision_picker(decisions_df)

    # Pull the selected objects
    selected_decision = next(d for d in decisions if d.decision_id == selected_decision_id)
    selected_features = feature_snapshots[selected_decision_id]
    selected_context = context_snapshots[selected_decision_id]
    selected_risk = risk_verdicts[selected_decision_id]
    selected_steps = reasoning_steps[selected_decision_id]

    st.divider()

    # --------------------------------------------------------
    # Top summary row
    # --------------------------------------------------------
    render_signal_explanation(selected_decision)

    st.divider()

    # --------------------------------------------------------
    # Central explainability row
    # --------------------------------------------------------
    left, right = st.columns(2)

    with left:
        render_feature_snapshot_table(selected_features)

    with right:
        render_context_panel(selected_context)

    st.divider()

    # --------------------------------------------------------
    # Risk + why summary
    # --------------------------------------------------------
    left, right = st.columns([2, 3])

    with left:
        render_risk_verdict_panel(selected_risk)

    with right:
        render_why_this_happened_card(selected_decision, selected_risk)

    st.divider()

    # --------------------------------------------------------
    # Reasoning chain
    # --------------------------------------------------------
    render_reasoning_chain(selected_steps)

    st.info(
        "Lesson 3 boundary: this is an explainability view, not a full replay or deep audit system. "
        "Replay, forensic review, and richer historical views belong in later lessons."
    )


if __name__ == "__main__":
    main()