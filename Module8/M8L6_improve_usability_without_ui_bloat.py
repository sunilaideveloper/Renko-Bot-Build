# module8_lesson6_improve_usability_without_ui_bloat.py

"""
MODULE 8 - LESSON 6
Improve Usability Without UI Bloat

PURPOSE
-------
This file refines the dashboard into a cleaner, more usable operator surface.

It does NOT try to add more features just for the sake of it.
It does one job clearly:

improve usability through layout discipline, hierarchy, alert priority,
and linkable event inspection.

WHY THIS FILE EXISTS
--------------------
By Lesson 6, the dashboard already has:
- core views
- explainability views
- safe controls
- replay and audit extensions

Now the learner needs to make the dashboard easier to read and easier to use.

The curriculum scope for this lesson is:
- clean layout
- useful hierarchy
- severity-based alerting
- linkable event views
- and the rule that premium feel must never come at the cost of operational clarity

WHAT THIS FILE BUILDS
---------------------
1) A clean, structured layout
2) A top-priority operational summary row
3) A severity-based alert rail
4) A recent event list with linkable event ids
5) A detailed event inspection panel
6) A usability rules panel showing what the layout is trying to achieve

HOW THIS FITS THE ARCHITECTURE
------------------------------
The dashboard is still downstream of:
- status
- signals
- risk
- execution
- state
- event logs

This lesson does not change the system architecture.
It changes how clearly the operator can read the architecture.

CRITICAL LESSON RULE
--------------------
Premium feel should come from clarity, control, and readability.
It should NOT come from visual clutter.

WHAT PROBLEM THIS PREVENTS
--------------------------
Without this refinement layer, the dashboard may still be:
- technically correct
- but harder to scan than it should be
- poor at separating important from unimportant
- slow to navigate when events matter

This file prevents that by improving usability without bloating the UI.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone, timedelta
from typing import List, Optional

import pandas as pd
import streamlit as st


# ============================================================
# DATA OBJECTS
# ============================================================
# These structures define the information used by the refined
# dashboard layout.
#
# The point is not to invent new bot logic.
# The point is to present existing logic more clearly.
# ============================================================

@dataclass
class TopStatus:
    """
    High-priority summary state.

    WHY THIS EXISTS
    ---------------
    Useful hierarchy means the operator should see the most important
    current information first, before lower-priority detail.
    """
    feed_status: str
    execution_status: str
    risk_status: str
    open_positions: int
    symbol: str
    mode: str
    last_update_utc: str


@dataclass
class AlertRow:
    """
    One alert item for the alert rail.

    WHY THIS EXISTS
    ---------------
    Severity-based alerting only works if the dashboard treats
    alert records explicitly rather than blending them into
    generic event noise.
    """
    alert_id: str
    timestamp_utc: str
    severity: str
    title: str
    message: str
    related_layer: str
    action_needed: str


@dataclass
class EventRow:
    """
    One recent event row.

    WHY THIS EXISTS
    ---------------
    Linkable event views need a stable event object with an id
    the dashboard can navigate to.
    """
    event_id: str
    timestamp_utc: str
    layer: str
    severity: str
    title: str
    message: str
    consequence: str


@dataclass
class UsabilityRule:
    """
    One lesson rule showing how the interface is being kept clean.

    WHY THIS EXISTS
    ---------------
    Lesson 6 is partly a design-discipline lesson.
    The learner should see the rules, not just the widgets.
    """
    rule_name: str
    why_it_exists: str
    what_problem_it_prevents: str


# ============================================================
# MOCK DATA BUILDERS
# ============================================================
# In the real dashboard, these values would come from the bot's
# current state and event stores.
#
# For teaching, we create a coherent mock example.
# ============================================================

def build_top_status() -> TopStatus:
    return TopStatus(
        feed_status="HEALTHY",
        execution_status="RUNNING",
        risk_status="APPROVED",
        open_positions=1,
        symbol="MES",
        mode="PaperSim / Read-First",
        last_update_utc=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    )


def build_alert_rows() -> List[AlertRow]:
    now = datetime.now(timezone.utc)

    return [
        AlertRow(
            alert_id="ALT-6001",
            timestamp_utc=(now - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            severity="CRITICAL",
            title="Daily Loss Constraint Near Trigger",
            message="Session drawdown is close to the configured daily loss threshold.",
            related_layer="Risk",
            action_needed="Operator should review whether further action remains appropriate.",
        ),
        AlertRow(
            alert_id="ALT-6002",
            timestamp_utc=(now - timedelta(minutes=6)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            severity="WARNING",
            title="Feed Heartbeat Slowed",
            message="Feed heartbeat briefly slowed but recovered before execution was paused.",
            related_layer="Data / Execution",
            action_needed="Monitor if the condition repeats.",
        ),
        AlertRow(
            alert_id="ALT-6003",
            timestamp_utc=(now - timedelta(minutes=11)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            severity="INFO",
            title="Recent Order Filled",
            message="Latest paper order filled and position state was updated.",
            related_layer="Execution",
            action_needed="No immediate action required.",
        ),
    ]


def build_event_rows() -> List[EventRow]:
    now = datetime.now(timezone.utc)

    return [
        EventRow(
            event_id="EV-6101",
            timestamp_utc=(now - timedelta(minutes=13)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            layer="Signals",
            severity="INFO",
            title="Long Trigger Emitted",
            message="Reference strategy emitted LONG_TRIGGERED after trend and momentum alignment.",
            consequence="Decision passed into risk layer.",
        ),
        EventRow(
            event_id="EV-6102",
            timestamp_utc=(now - timedelta(minutes=12)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            layer="Risk",
            severity="INFO",
            title="Risk Approved",
            message="Requested size accepted without clipping.",
            consequence="Execution was allowed to proceed.",
        ),
        EventRow(
            event_id="EV-6103",
            timestamp_utc=(now - timedelta(minutes=11)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            layer="Execution",
            severity="INFO",
            title="Paper Order Filled",
            message="Order moved through submission and fill state cleanly.",
            consequence="Position and P&L state updated.",
        ),
        EventRow(
            event_id="EV-6104",
            timestamp_utc=(now - timedelta(minutes=6)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            layer="Data / Execution",
            severity="WARNING",
            title="Heartbeat Delay",
            message="Data heartbeat delay approached stale threshold.",
            consequence="No pause triggered, but condition was logged for operator review.",
        ),
        EventRow(
            event_id="EV-6105",
            timestamp_utc=(now - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S UTC"),
            layer="Risk",
            severity="CRITICAL",
            title="Risk Pressure Elevated",
            message="Daily loss usage increased materially during the session.",
            consequence="Further signal approvals may soon be constrained.",
        ),
    ]


def build_usability_rules() -> List[UsabilityRule]:
    return [
        UsabilityRule(
            rule_name="One primary reading path",
            why_it_exists="The operator should know where to start reading the screen.",
            what_problem_it_prevents="Stops the dashboard feeling visually chaotic.",
        ),
        UsabilityRule(
            rule_name="High severity first",
            why_it_exists="Critical items need stronger visibility than normal info rows.",
            what_problem_it_prevents="Stops urgent issues being buried in noise.",
        ),
        UsabilityRule(
            rule_name="Detail on demand",
            why_it_exists="Important detail should be available without filling the whole screen all the time.",
            what_problem_it_prevents="Stops the interface becoming bloated.",
        ),
        UsabilityRule(
            rule_name="Link events to deeper inspection",
            why_it_exists="The operator should move quickly from summary to detail.",
            what_problem_it_prevents="Stops event review becoming a manual hunt.",
        ),
        UsabilityRule(
            rule_name="Premium through clarity",
            why_it_exists="A serious dashboard should feel clean and deliberate.",
            what_problem_it_prevents="Stops style from overriding operational clarity.",
        ),
    ]


# ============================================================
# QUERY PARAM HELPERS
# ============================================================
# We use query params so event detail can be linkable.
# This is one of the lesson's core requirements.
#
# IMPORTANT FIX
# -------------
# The original version rendered markdown links like:
#   (?event_id=EV-6101)
#
# In practice, that behaves like navigation rather than a reliable
# in-app selection control.
#
# The fix below uses Streamlit's supported query param API directly:
# - read selected event from st.query_params
# - write selected event into st.query_params on click
# - rerun the app so the detail panel updates immediately
# ============================================================

def get_selected_event_id() -> Optional[str]:
    """
    Read selected event id from the URL query params.

    WHY THIS EXISTS
    ---------------
    Linkable event views work best when a specific event can be
    opened directly from a summary link or restored from the URL.
    """
    value = st.query_params.get("event_id", None)

    if isinstance(value, list):
        return value[0] if value else None

    if value is None or str(value).strip() == "":
        return None

    return str(value)


def set_selected_event_id(event_id: str) -> None:
    """
    Write the selected event id into the URL state.

    WHY THIS EXISTS
    ---------------
    This keeps the lesson's 'linkable event view' idea intact while
    making the interaction behave like a proper in-app drill-down.
    """
    st.query_params["event_id"] = str(event_id)
    st.rerun()


def clear_selected_event_id() -> None:
    """
    Remove the selected event id from the URL state.

    WHY THIS EXISTS
    ---------------
    The operator should be able to return the detail panel to its
    neutral state without refreshing the whole app manually.
    """
    params = dict(st.query_params)

    if "event_id" in params:
        params.pop("event_id", None)
        st.query_params.clear()

        if params:
            st.query_params.from_dict(params)

        st.rerun()


# ============================================================
# DISPLAY HELPERS
# ============================================================

def render_top_status(status: TopStatus) -> None:
    """
    Render the highest-priority summary row.

    WHY THIS EXISTS
    ---------------
    Useful hierarchy starts by showing what matters most now:
    health, readiness, exposure, and context.
    """
    st.subheader("Top-Priority Operational Summary")

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Feed", status.feed_status)
    c2.metric("Execution", status.execution_status)
    c3.metric("Risk", status.risk_status)
    c4.metric("Open Positions", status.open_positions)
    c5.metric("Symbol", status.symbol)

    st.write(f"**Mode**: {status.mode}")
    st.write(f"**Last Update**: {status.last_update_utc}")


def render_alert_rail(alerts: List[AlertRow]) -> None:
    """
    Render the severity-based alert rail.

    WHY THIS EXISTS
    ---------------
    Lesson 6 requires severity-based alerting.
    The point is to distinguish important from less important.
    """
    st.subheader("Severity-Based Alert Rail")

    severity_order = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
    sorted_alerts = sorted(alerts, key=lambda x: severity_order.get(x.severity, 99))

    for alert in sorted_alerts:
        body = (
            f"**{alert.title}**  \n"
            f"{alert.message}  \n"
            f"**Layer**: {alert.related_layer}  \n"
            f"**Action Needed**: {alert.action_needed}  \n"
            f"**Time**: {alert.timestamp_utc}"
        )

        if alert.severity == "CRITICAL":
            st.error(body)
        elif alert.severity == "WARNING":
            st.warning(body)
        else:
            st.info(body)


def render_recent_events(events_df: pd.DataFrame, selected_event_id: Optional[str]) -> None:
    """
    Render the recent event list with truly clickable event ids.

    WHY THIS EXISTS
    ---------------
    Linkable event views let the operator move from summary to detail
    quickly, rather than manually hunting through history.

    IMPORTANT FIX
    -------------
    The event ids are now real Streamlit buttons.
    Clicking one updates st.query_params['event_id'] and reruns
    the app, which means the detail panel below actually changes.
    """
    st.subheader("Recent Event Views")

    st.markdown(
        """
        Click an event id to open that event directly in the detail panel below.
        """
    )

    header_cols = st.columns([1.1, 2.0, 1.0, 2.4, 1.5, 1.0])
    header_cols[0].markdown("**Event ID**")
    header_cols[1].markdown("**Time**")
    header_cols[2].markdown("**Severity**")
    header_cols[3].markdown("**Title**")
    header_cols[4].markdown("**Layer**")
    header_cols[5].markdown("**State**")

    for _, row in events_df.iterrows():
        is_selected = row["event_id"] == selected_event_id

        c1, c2, c3, c4, c5, c6 = st.columns([1.1, 2.0, 1.0, 2.4, 1.5, 1.0])

        if c1.button(
            row["event_id"],
            key=f"event_select_{row['event_id']}",
            use_container_width=True,
        ):
            set_selected_event_id(str(row["event_id"]))

        c2.write(row["timestamp_utc"])
        c3.write(row["severity"])
        c4.write(row["title"])
        c5.write(row["layer"])
        c6.write("SELECTED" if is_selected else "")

    st.markdown("**Compact Event Summary Table**")
    events_display_df = events_df.copy()
    events_display_df.insert(
        0,
        "selected",
        events_display_df["event_id"].apply(
            lambda x: "YES" if x == selected_event_id else ""
        ),
    )
    st.dataframe(events_display_df, width="stretch", height=220)


def render_event_detail(events_df: pd.DataFrame, selected_event_id: Optional[str]) -> None:
    """
    Render one selected event in detail.

    WHY THIS EXISTS
    ---------------
    This turns the event list into a navigable review surface rather
    than a dead-end summary.
    """
    st.subheader("Linkable Event Detail")

    if not selected_event_id:
        st.write("No event selected. Use an event id button above to open one.")
        return

    matched = events_df[events_df["event_id"] == selected_event_id]

    if matched.empty:
        st.write(f"No event found for event_id = {selected_event_id}")

        c1, _ = st.columns([1, 6])
        with c1:
            if st.button("Clear Selection", key="clear_missing_event"):
                clear_selected_event_id()
        return

    row = matched.iloc[0]

    c1, c2, c3 = st.columns(3)
    c1.metric("Event ID", row["event_id"])
    c2.metric("Layer", row["layer"])
    c3.metric("Severity", row["severity"])

    st.write(f"**Time**: {row['timestamp_utc']}")
    st.write(f"**Title**: {row['title']}")
    st.write(f"**Message**: {row['message']}")
    st.write(f"**Consequence**: {row['consequence']}")

    action_cols = st.columns([1.2, 4.8])
    with action_cols[0]:
        if st.button("Clear Selection", key="clear_selected_event"):
            clear_selected_event_id()

    with action_cols[1]:
        st.caption(
            f"Direct state is stored in the URL query param: ?event_id={row['event_id']}"
        )

    st.caption(
        "This is the point of linkable event views: summary first, detail on demand."
    )


def render_usability_rules(rules_df: pd.DataFrame) -> None:
    """
    Render the usability rules panel.

    WHY THIS EXISTS
    ---------------
    Lesson 6 is about disciplined refinement. The student should see
    the design rules explicitly.
    """
    st.subheader("Usability Rules Behind This Layout")
    st.dataframe(rules_df, width="stretch", height=240)


def render_hierarchy_note() -> None:
    """
    Render the reading order note.

    WHY THIS EXISTS
    ---------------
    A clean layout should guide the operator through a deliberate
    reading path.
    """
    st.subheader("Reading Hierarchy")
    st.markdown(
        """
        This layout is intentionally structured in this order:

        1. **Current operational state**
        2. **Highest-severity alerts**
        3. **Recent event summaries**
        4. **Detailed inspection on demand**
        5. **Design rules behind the layout**

        That hierarchy is what makes the dashboard easier to scan under pressure.
        """
    )


# ============================================================
# MAIN STREAMLIT APP
# ============================================================

def main() -> None:
    st.set_page_config(
        page_title="Module 8 - Lesson 6 - Usability Without UI Bloat",
        layout="wide",
    )

    st.title("Module 8 - Lesson 6 - Improve Usability Without UI Bloat")
    st.caption(
        "Refine the dashboard through layout discipline, hierarchy, alert priority, and linkable event inspection."
    )

    # --------------------------------------------------------
    # Build reference state
    # --------------------------------------------------------
    top_status = build_top_status()
    alert_rows = build_alert_rows()
    events_df = pd.DataFrame([asdict(row) for row in build_event_rows()])
    rules_df = pd.DataFrame([asdict(row) for row in build_usability_rules()])
    selected_event_id = get_selected_event_id()

    # --------------------------------------------------------
    # Highest priority row
    # --------------------------------------------------------
    render_top_status(top_status)

    st.divider()

    # --------------------------------------------------------
    # Main usability structure:
    # left = main operational reading path
    # right = alert rail
    #
    # WHY THIS EXISTS
    # ---------------
    # This gives the dashboard a clearer hierarchy:
    # primary reading content on the left,
    # severity-prioritised interruptions on the right.
    # --------------------------------------------------------
    left, right = st.columns([3, 2])

    with left:
        render_hierarchy_note()
        st.divider()
        render_recent_events(events_df, selected_event_id)
        st.divider()
        render_event_detail(events_df, selected_event_id)

    with right:
        render_alert_rail(alert_rows)

    st.divider()

    # --------------------------------------------------------
    # Design rules panel
    # --------------------------------------------------------
    render_usability_rules(rules_df)

    st.info(
        "Lesson 6 boundary: this is a usability refinement layer. "
        "The dashboard should feel more professional because it is clearer and faster to read, "
        "not because it is louder or more decorative."
    )


if __name__ == "__main__":
    main()