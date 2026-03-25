# module8_lesson4_safe_control_inputs.py

"""
MODULE 8 - LESSON 4
Add Safe Control Inputs

PURPOSE
-------
This file builds a read-first dashboard control panel that exposes
a SMALL, SAFE, and BOUNDED set of operator inputs.

It does NOT try to turn the dashboard into a free-form admin console.

WHY THIS FILE EXISTS
--------------------
By Lesson 4, the dashboard already has:
- core views
- explainability views
- visibility into state, risk, execution, and recent actions

Now the learner needs a limited set of practical controls.

The curriculum scope for this lesson is:
- pause trading
- flatten positions
- toggle strategy modes
- bounded risk controls
- and understanding what a user should NEVER casually meddle with

WHAT THIS FILE BUILDS
---------------------
1) System state snapshot
2) Pause trading control
3) Flatten positions control with explicit confirmation
4) Strategy mode toggle using bounded, predefined modes
5) Risk profile control using bounded, predefined profiles
6) A list of controls that are NOT safe to expose casually
7) A control event log

HOW THIS FITS THE ARCHITECTURE
------------------------------
The dashboard is not the source of trading logic.
It is the operator-facing surface for:
- visibility
- explanation
- limited intervention

These controls sit on top of the machine.
They should manage allowed operating states, not rewrite core internals.

CRITICAL LESSON RULE
--------------------
A control is only safe if it is:
- bounded
- intentional
- explicit
- logged
- operationally meaningful

WHAT PROBLEM THIS PREVENTS
--------------------------
Without safe-control discipline, students often build dashboards that:
- expose too many internal levers
- allow casual state mutation
- blur operation and engineering
- make the bot less trustworthy

This file prevents that by exposing only a small reference set.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import List, Dict

import pandas as pd
import streamlit as st


# ============================================================
# DATA OBJECTS
# ============================================================
# These structures define the dashboard's safe-control state.
# The point is to keep the operational controls explicit rather
# than smuggling them into random ad hoc widgets.
# ============================================================

@dataclass
class ControlState:
    """
    Current operator-control state.

    WHY THIS EXISTS
    ---------------
    The dashboard should show the current control posture of the
    machine, not just offer buttons without context.
    """
    trading_paused: bool
    strategy_mode: str
    risk_profile: str
    open_positions: int
    flatten_pending: bool
    last_control_update_utc: str


@dataclass
class PositionRow:
    """
    Current open position state.

    WHY THIS EXISTS
    ---------------
    Flattening positions only makes sense when the operator can
    see what exposure exists right now.
    """
    symbol: str
    side: str
    quantity: int
    average_entry_price: float
    unrealized_pnl: float


@dataclass
class ControlEvent:
    """
    One control event in the dashboard audit trail.

    WHY THIS EXISTS
    ---------------
    Safe controls should always be visible and reviewable.
    That means the dashboard should log what was changed.
    """
    timestamp_utc: str
    control_name: str
    action: str
    outcome: str
    note: str


@dataclass
class RiskProfile:
    """
    One bounded risk profile.

    WHY THIS EXISTS
    ---------------
    The dashboard may safely expose only predefined risk profiles,
    not free-form risk architecture edits.
    """
    profile_name: str
    max_position_size: int
    daily_loss_limit: float
    aggressiveness_label: str
    explanation: str


@dataclass
class UnsafeControlRow:
    """
    One example of something that should not be exposed casually.

    WHY THIS EXISTS
    ---------------
    Lesson 4 is partly about restraint.
    The student should be shown what NOT to expose.
    """
    unsafe_item: str
    why_not_safe: str
    better_home: str


# ============================================================
# REFERENCE CONFIG
# ============================================================
# These are the bounded, predefined modes and profiles that the
# dashboard is allowed to expose.
# ============================================================

ALLOWED_STRATEGY_MODES = [
    "ACTIVE",
    "PAUSED",
    "LONG_ONLY",
    "SHORT_ONLY",
    "OBSERVE_ONLY",
]

RISK_PROFILES: Dict[str, RiskProfile] = {
    "NORMAL": RiskProfile(
        profile_name="NORMAL",
        max_position_size=3,
        daily_loss_limit=750.0,
        aggressiveness_label="Standard",
        explanation="Reference operating profile for normal conditions."
    ),
    "DEFENSIVE": RiskProfile(
        profile_name="DEFENSIVE",
        max_position_size=1,
        daily_loss_limit=400.0,
        aggressiveness_label="Reduced",
        explanation="Tighter profile for uncertain or poorer operating conditions."
    ),
    "TIGHT_LOCK": RiskProfile(
        profile_name="TIGHT_LOCK",
        max_position_size=0,
        daily_loss_limit=250.0,
        aggressiveness_label="Minimal",
        explanation="Highly defensive profile intended to suppress fresh action."
    ),
}


# ============================================================
# SESSION STATE HELPERS
# ============================================================
# Streamlit reruns the script on interaction, so we use session
# state to preserve the control state and event history.
# ============================================================

def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def init_session_state() -> None:
    """
    Initialise reference dashboard state.

    WHY THIS EXISTS
    ---------------
    The lesson needs a stable control environment that the learner
    can interact with without relying on any live broker or engine.
    """
    if "control_state" not in st.session_state:
        st.session_state.control_state = ControlState(
            trading_paused=False,
            strategy_mode="ACTIVE",
            risk_profile="NORMAL",
            open_positions=1,
            flatten_pending=False,
            last_control_update_utc=now_utc(),
        )

    if "positions" not in st.session_state:
        st.session_state.positions = [
            PositionRow(
                symbol="MES",
                side="LONG",
                quantity=2,
                average_entry_price=5310.25,
                unrealized_pnl=48.00,
            )
        ]

    if "control_events" not in st.session_state:
        st.session_state.control_events = [
            ControlEvent(
                timestamp_utc=now_utc(),
                control_name="SYSTEM",
                action="INITIALISE",
                outcome="SUCCESS",
                note="Reference Lesson 4 control panel initialised.",
            )
        ]


def add_event(control_name: str, action: str, outcome: str, note: str) -> None:
    """
    Append one control event.

    WHY THIS EXISTS
    ---------------
    Safe controls should leave an audit trail.
    """
    st.session_state.control_events.insert(
        0,
        ControlEvent(
            timestamp_utc=now_utc(),
            control_name=control_name,
            action=action,
            outcome=outcome,
            note=note,
        )
    )
    st.session_state.control_state.last_control_update_utc = now_utc()


# ============================================================
# CONTROL ACTIONS
# ============================================================
# Each action is small, explicit, and bounded.
# None of them rewrites the bot's internal logic.
# ============================================================

def set_pause_trading(should_pause: bool) -> None:
    """
    Pause or resume new trading action.

    SAFE BEHAVIOUR
    --------------
    This only changes whether fresh trading is allowed.
    It does not:
    - kill the app
    - erase state
    - force-close positions
    """
    state = st.session_state.control_state
    state.trading_paused = should_pause

    if should_pause:
        add_event(
            control_name="PAUSE_TRADING",
            action="SET_TRUE",
            outcome="SUCCESS",
            note="New trading activity paused. Visibility remains active."
        )
    else:
        add_event(
            control_name="PAUSE_TRADING",
            action="SET_FALSE",
            outcome="SUCCESS",
            note="New trading activity resumed."
        )


def set_strategy_mode(new_mode: str) -> None:
    """
    Change strategy mode using bounded predefined modes only.

    SAFE BEHAVIOUR
    --------------
    This function rejects unknown modes rather than allowing the
    dashboard to invent new strategy states casually.
    """
    if new_mode not in ALLOWED_STRATEGY_MODES:
        add_event(
            control_name="STRATEGY_MODE",
            action=f"REJECT_{new_mode}",
            outcome="FAILED",
            note="Rejected invalid strategy mode request."
        )
        return

    st.session_state.control_state.strategy_mode = new_mode
    add_event(
        control_name="STRATEGY_MODE",
        action=f"SET_{new_mode}",
        outcome="SUCCESS",
        note=f"Strategy mode changed to {new_mode}."
    )


def set_risk_profile(new_profile: str) -> None:
    """
    Change risk posture using predefined bounded profiles only.

    SAFE BEHAVIOUR
    --------------
    This does NOT let the operator type arbitrary values for:
    - leverage
    - formulas
    - raw sizing equations
    - open-ended risk architecture
    """
    if new_profile not in RISK_PROFILES:
        add_event(
            control_name="RISK_PROFILE",
            action=f"REJECT_{new_profile}",
            outcome="FAILED",
            note="Rejected unknown risk profile."
        )
        return

    st.session_state.control_state.risk_profile = new_profile
    add_event(
        control_name="RISK_PROFILE",
        action=f"SET_{new_profile}",
        outcome="SUCCESS",
        note=f"Risk profile changed to {new_profile}."
    )


def request_flatten_positions() -> None:
    """
    Mark that a flatten action has been requested.

    SAFE BEHAVIOUR
    --------------
    Flatten is a serious action. We separate request from confirm
    so the user does not flatten casually by accident.
    """
    st.session_state.control_state.flatten_pending = True
    add_event(
        control_name="FLATTEN_POSITIONS",
        action="REQUEST",
        outcome="PENDING",
        note="Flatten request created. Waiting for explicit confirmation."
    )


def cancel_flatten_request() -> None:
    """
    Cancel a pending flatten request.
    """
    st.session_state.control_state.flatten_pending = False
    add_event(
        control_name="FLATTEN_POSITIONS",
        action="CANCEL_REQUEST",
        outcome="SUCCESS",
        note="Flatten request cancelled."
    )


def confirm_flatten_positions() -> None:
    """
    Flatten current open positions.

    SAFE BEHAVIOUR
    --------------
    This is still a mock teaching action, but it models the correct
    operational behaviour:
    - explicit confirmation
    - event log entry
    - position state update
    """
    positions = st.session_state.positions

    if len(positions) == 0:
        st.session_state.control_state.flatten_pending = False
        add_event(
            control_name="FLATTEN_POSITIONS",
            action="CONFIRM",
            outcome="NO_ACTION",
            note="Flatten confirmed, but there were no open positions."
        )
        return

    flattened_count = len(positions)
    st.session_state.positions = []
    st.session_state.control_state.open_positions = 0
    st.session_state.control_state.flatten_pending = False

    add_event(
        control_name="FLATTEN_POSITIONS",
        action="CONFIRM",
        outcome="SUCCESS",
        note=f"Flattened {flattened_count} open position set(s) to flat state."
    )


# ============================================================
# MOCK REFERENCE TABLES
# ============================================================

def build_unsafe_controls_table() -> pd.DataFrame:
    """
    Build examples of unsafe dashboard controls.

    WHY THIS EXISTS
    ---------------
    Lesson 4 is partly a restraint lesson.
    """
    rows = [
        UnsafeControlRow(
            unsafe_item="Raw signal formula editing",
            why_not_safe="Lets the operator mutate core logic casually during operation.",
            better_home="Code / development layer"
        ),
        UnsafeControlRow(
            unsafe_item="Feature formula overrides",
            why_not_safe="Breaks explainability and consistency if changed ad hoc from the dashboard.",
            better_home="Code / research layer"
        ),
        UnsafeControlRow(
            unsafe_item="Arbitrary leverage input",
            why_not_safe="Open-ended exposure control is too dangerous for a casual dashboard widget.",
            better_home="Risk architecture / controlled config"
        ),
        UnsafeControlRow(
            unsafe_item="Manual hidden state rewrite",
            why_not_safe="Destroys auditability and can desynchronise the machine.",
            better_home="Operational recovery tooling"
        ),
        UnsafeControlRow(
            unsafe_item="Execution lifecycle state editing",
            why_not_safe="Order state should be explicit and system-owned, not user-mutated casually.",
            better_home="Execution / recovery admin tooling"
        ),
    ]
    return pd.DataFrame([asdict(row) for row in rows])


# ============================================================
# DISPLAY HELPERS
# ============================================================

def render_current_control_state() -> None:
    """
    Render the current dashboard control posture.

    WHY THIS EXISTS
    ---------------
    The operator should see the current control state before using
    any input widgets.
    """
    state: ControlState = st.session_state.control_state
    profile = RISK_PROFILES[state.risk_profile]

    st.subheader("Current Control State")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Trading Paused", "YES" if state.trading_paused else "NO")
    c2.metric("Strategy Mode", state.strategy_mode)
    c3.metric("Risk Profile", state.risk_profile)
    c4.metric("Open Positions", state.open_positions)

    st.write(f"**Last Control Update**: {state.last_control_update_utc}")
    st.write(f"**Profile Max Position Size**: {profile.max_position_size}")
    st.write(f"**Profile Daily Loss Limit**: {profile.daily_loss_limit:.2f}")
    st.write(f"**Profile Aggressiveness**: {profile.aggressiveness_label}")
    st.write(f"**Profile Explanation**: {profile.explanation}")


def render_open_positions() -> None:
    """
    Show current open positions.

    WHY THIS EXISTS
    ---------------
    Flatten is safer and more understandable when the operator can
    see what would actually be flattened.
    """
    st.subheader("Open Positions")

    positions = st.session_state.positions
    if len(positions) == 0:
        st.write("No open positions.")
        return

    df = pd.DataFrame([asdict(row) for row in positions])
    st.dataframe(df, width="stretch", height=180)


def render_pause_controls() -> None:
    """
    Render pause / resume controls.

    WHY THIS EXISTS
    ---------------
    Pause trading is one of the safest and most useful operator inputs.
    """
    st.subheader("Pause Trading")

    state: ControlState = st.session_state.control_state

    st.write(
        "Pause trading stops new trade action while leaving visibility, state, and logs alive."
    )

    c1, c2 = st.columns(2)

    with c1:
        if st.button("Pause Trading", use_container_width=True):
            set_pause_trading(True)

    with c2:
        if st.button("Resume Trading", use_container_width=True):
            set_pause_trading(False)

    st.caption(
        f"Current setting: {'PAUSED' if state.trading_paused else 'RUNNING'}"
    )


def render_flatten_controls() -> None:
    """
    Render flatten controls with confirmation.

    WHY THIS EXISTS
    ---------------
    Flatten is a strong control and should not be one casual click.
    """
    st.subheader("Flatten Positions")

    state: ControlState = st.session_state.control_state
    has_positions = len(st.session_state.positions) > 0

    st.write(
        "Flatten positions is a stronger control than pause. "
        "It actively changes exposure and should require explicit confirmation."
    )

    if not state.flatten_pending:
        if st.button(
            "Request Flatten Positions",
            use_container_width=True,
            disabled=not has_positions
        ):
            request_flatten_positions()

        if not has_positions:
            st.caption("Flatten request unavailable because there are no open positions.")
    else:
        st.warning(
            "Flatten request pending. Confirm only if you intend to close current exposure."
        )

        confirm_checked = st.checkbox(
            "I understand this will flatten current open exposure."
        )

        c1, c2 = st.columns(2)

        with c1:
            if st.button(
                "Confirm Flatten",
                use_container_width=True,
                disabled=not confirm_checked
            ):
                confirm_flatten_positions()

        with c2:
            if st.button("Cancel Flatten", use_container_width=True):
                cancel_flatten_request()


def render_strategy_mode_controls() -> None:
    """
    Render bounded strategy mode controls.

    WHY THIS EXISTS
    ---------------
    Strategy mode changes may be useful, but only as predefined,
    supported operating states.
    """
    st.subheader("Toggle Strategy Modes")

    state: ControlState = st.session_state.control_state

    st.write(
        "Only predefined valid modes are exposed here. "
        "The dashboard does not allow ad hoc signal-logic editing."
    )

    selected_mode = st.selectbox(
        "Choose strategy mode",
        options=ALLOWED_STRATEGY_MODES,
        index=ALLOWED_STRATEGY_MODES.index(state.strategy_mode),
    )

    if st.button("Apply Strategy Mode", use_container_width=True):
        set_strategy_mode(selected_mode)


def render_risk_profile_controls() -> None:
    """
    Render bounded risk controls via predefined profiles.

    WHY THIS EXISTS
    ---------------
    This is the safe way to expose risk controls:
    bounded profiles, not arbitrary free-form edits.
    """
    st.subheader("Bounded Risk Controls")

    state: ControlState = st.session_state.control_state

    st.write(
        "This dashboard exposes only predefined risk profiles. "
        "It does not allow free-form edits to core risk formulas."
    )

    profile_names = list(RISK_PROFILES.keys())
    selected_profile = st.selectbox(
        "Choose risk profile",
        options=profile_names,
        index=profile_names.index(state.risk_profile),
    )

    profile = RISK_PROFILES[selected_profile]
    st.write(f"**Max Position Size**: {profile.max_position_size}")
    st.write(f"**Daily Loss Limit**: {profile.daily_loss_limit:.2f}")
    st.write(f"**Aggressiveness**: {profile.aggressiveness_label}")
    st.write(f"**Explanation**: {profile.explanation}")

    if st.button("Apply Risk Profile", use_container_width=True):
        set_risk_profile(selected_profile)


def render_unsafe_controls() -> None:
    """
    Render the list of controls that should not be exposed casually.

    WHY THIS EXISTS
    ---------------
    Lesson 4 is not only about what to expose.
    It is also about what to keep OUT of the dashboard.
    """
    st.subheader("What Should Never Be Exposed Casually")

    st.markdown(
        """
        These do **not** belong as casual front-end controls:

        - raw feature formulas
        - signal logic internals
        - core risk formulas
        - execution lifecycle internals
        - hidden state rewrites
        """
    )

    df = build_unsafe_controls_table()
    st.dataframe(df, width="stretch", height=240)


def render_control_event_log() -> None:
    """
    Render recent control events.

    WHY THIS EXISTS
    ---------------
    Dashboard controls should be auditable and reviewable.
    """
    st.subheader("Control Event Log")
    df = pd.DataFrame([asdict(event) for event in st.session_state.control_events])
    st.dataframe(df, width="stretch", height=260)


# ============================================================
# MAIN STREAMLIT APP
# ============================================================

def main() -> None:
    st.set_page_config(
        page_title="Module 8 - Lesson 4 - Safe Control Inputs",
        layout="wide"
    )

    st.title("Module 8 - Lesson 4 - Add Safe Control Inputs")
    st.caption(
        "Reference control panel. Small number of bounded, auditable operator inputs."
    )

    init_session_state()

    # Keep open position count aligned with current session state.
    st.session_state.control_state.open_positions = len(st.session_state.positions)

    # --------------------------------------------------------
    # Top state view
    # --------------------------------------------------------
    render_current_control_state()

    st.divider()

    # --------------------------------------------------------
    # Exposure context
    # --------------------------------------------------------
    render_open_positions()

    st.divider()

    # --------------------------------------------------------
    # Safe controls
    # --------------------------------------------------------
    left, right = st.columns(2)

    with left:
        render_pause_controls()
        st.divider()
        render_strategy_mode_controls()

    with right:
        render_flatten_controls()
        st.divider()
        render_risk_profile_controls()

    st.divider()

    # --------------------------------------------------------
    # Unsafe controls warning
    # --------------------------------------------------------
    render_unsafe_controls()

    st.divider()

    # --------------------------------------------------------
    # Control audit trail
    # --------------------------------------------------------
    render_control_event_log()

    st.info(
        "Lesson 4 boundary: this is a safe control layer, not a free-form admin console. "
        "Only bounded, operationally legitimate controls belong here."
    )


if __name__ == "__main__":
    main()