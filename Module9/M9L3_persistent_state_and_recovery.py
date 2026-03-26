#!/usr/bin/env python3
"""
MODULE 9 - LESSON 3
Build Persistent State and Recovery

WHAT THIS FILE DOES
-------------------
This file builds the reference persistent state and recovery layer for the bot.

It creates and manages:
- runtime state
- position state
- recovery checkpoints
- recovery verdicts
- a small recovery journal

WHY THIS EXISTS
---------------
Logs tell the story of what happened.
Persistent state tells the bot what it currently believes is true.
Recovery logic decides whether that belief is safe enough to trust on restart.

Without persistent state and recovery discipline, a bot can:
- forget open positions
- forget pending orders
- replay old events
- duplicate orders
- restart from unsafe assumptions

That is why this lesson exists.

HOW IT FITS INTO THE COURSE ARCHITECTURE
----------------------------------------
raw market data
-> transformation
-> features
-> signals
-> risk
-> execution
-> dashboard
-> operations

This file belongs inside the operations layer.

It does NOT:
- connect to a broker
- reconcile against a live broker API
- use a production database
- run the full strategy engine

This lesson builds the local-first reference path:
- JSON state files
- explicit checkpoint files
- explicit recovery verdicts

TEACHING DESIGN
---------------
This script intentionally runs two demo scenarios:

1) CLEAN RESTART DEMO
   - session ends cleanly
   - one position remains open
   - recovery verdict should be cautious, not blind

2) DIRTY RESTART DEMO
   - session is interrupted mid-flow
   - one pending order remains unresolved
   - recovery verdict should block resume

This makes the difference between clean and dirty restart behaviour very clear.

IMPORTANT OPERATIONAL PRINCIPLE
-------------------------------
Never resume a bot because the operator "thinks it is fine".
Resume only from:
- persisted state
- last known checkpoint
- explicit recovery rules
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional
import json
import shutil
import uuid


# ======================================================================================
# SECTION 1 - TIME HELPERS
# ======================================================================================
# Persistent state and recovery depend on reliable timestamps.
# UTC is used throughout to remove timezone ambiguity from the machine-readable files.
# ======================================================================================

UTC = timezone.utc


def utc_now() -> datetime:
    """Return a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def utc_now_iso() -> str:
    """
    Return a stable UTC timestamp string.

    EXAMPLE
    -------
    2026-03-25T20:40:12Z

    WHY THIS EXISTS
    ---------------
    State, checkpoints, and verdicts need consistent timestamps.
    """
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


# ======================================================================================
# SECTION 2 - SIMPLE FILE HELPERS
# ======================================================================================
# This section keeps the file IO explicit.
# In operations work, boring and predictable is better than clever and hidden.
# ======================================================================================

def ensure_dir(path: Path) -> None:
    """Create a directory if it does not already exist."""
    path.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    """
    Write a JSON file in readable format.

    WHY THIS EXISTS
    ---------------
    The state files in this lesson are designed to be inspectable by students.
    """
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def read_json_or_default(path: Path, default_payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Read JSON if it exists, otherwise create it from a default payload and return that.

    WHY THIS EXISTS
    ---------------
    This makes the state layer self-bootstrap safely.
    """
    if not path.exists():
        write_json(path, default_payload)
        return default_payload
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def append_jsonl(path: Path, payload: Dict[str, Any]) -> None:
    """
    Append one JSON object as one JSONL row.

    WHY THIS EXISTS
    ---------------
    Recovery actions should leave a small journal trail.
    One line per event keeps it append-only and easy to review.
    """
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


# ======================================================================================
# SECTION 3 - DATA SHAPES
# ======================================================================================
# These dataclasses make the state and recovery model explicit for the student.
# This is better teaching than burying the structure inside random dictionaries.
# ======================================================================================

@dataclass
class RuntimeState:
    """
    The bot's runtime truth between sessions.

    WHAT THIS FILE IS FOR
    ---------------------
    This stores the operational truth the bot must not lose on restart.

    EXAMPLES
    --------
    - was the session still marked RUNNING?
    - what was the last processed event ID?
    - was execution paused?
    - did the bot believe recovery was required?
    """
    state_version: str
    bot_name: str
    deployment_mode: str
    trading_mode: str
    current_session_id: Optional[str]
    previous_session_id: Optional[str]
    session_status: str
    execution_state: str
    last_start_utc: Optional[str]
    last_stop_utc: Optional[str]
    last_shutdown_status: str
    recovery_required: bool
    recovery_reason: Optional[str]
    last_processed_event_id: int
    next_expected_event_id: int
    last_submitted_order_event_id: Optional[int]
    open_position_count: int
    open_order_count: int
    last_checkpoint_id: Optional[str]
    last_checkpoint_utc: Optional[str]


@dataclass
class PositionState:
    """
    The bot's current exposure truth.

    WHY THIS IS SEPARATE
    --------------------
    Position state is important enough to deserve its own file.
    It should not be a hidden nested object inside an unrelated runtime blob.

    This separation makes later reconciliation and review easier.
    """
    as_of_utc: str
    net_exposure_state: str
    positions: List[Dict[str, Any]]
    pending_orders: List[Dict[str, Any]]


@dataclass
class RecoveryCheckpoint:
    """
    A point-in-time operational snapshot.

    WHY THIS EXISTS
    ---------------
    Recovery should not rely only on the latest runtime_state file.
    A checkpoint gives the operator a deliberate restart reference point.

    WHAT IT CAPTURES
    ----------------
    - session ID
    - last processed event boundary
    - current execution state
    - open exposure snapshot
    - pending order snapshot
    - shutdown intent
    """
    checkpoint_id: str
    checkpoint_ts_utc: str
    session_id: Optional[str]
    checkpoint_reason: str
    shutdown_intent: str
    execution_state: str
    last_processed_event_id: int
    next_expected_event_id: int
    open_position_count: int
    open_order_count: int
    open_positions_digest: List[Dict[str, Any]]
    pending_orders_digest: List[Dict[str, Any]]


@dataclass
class RecoveryVerdict:
    """
    Explicit verdict produced before restart.

    ALLOWED VERDICTS
    ----------------
    SAFE_FRESH_START
    SAFE_RESUME
    RESUME_WITH_CAUTION
    RESUME_BLOCKED

    WHY THIS EXISTS
    ---------------
    Recovery should not be a vague operator feeling.
    It should be an explicit machine-readable decision with reasons and actions.
    """
    verdict_ts_utc: str
    namespace: str
    verdict: str
    safe_to_resume: bool
    manual_review_required: bool
    dirty_shutdown_detected: bool
    reason: str
    required_actions: List[str]
    resume_from_event_id: int
    open_position_count: int
    open_order_count: int
    checkpoint_id: Optional[str]
    runtime_state_path: str
    position_state_path: str
    checkpoint_path: str


# ======================================================================================
# SECTION 4 - DEFAULT STATE BUILDERS
# ======================================================================================
# These helper functions define the initial file structures cleanly.
# ======================================================================================

def default_runtime_state() -> Dict[str, Any]:
    """Create the initial runtime state payload."""
    return asdict(
        RuntimeState(
            state_version="module9_lesson3_v1",
            bot_name="RENKO_BOT_BUILD",
            deployment_mode="LOCAL_FIRST",
            trading_mode="PAPER_SIM_REFERENCE_PATH",
            current_session_id=None,
            previous_session_id=None,
            session_status="NOT_STARTED",
            execution_state="STOPPED",
            last_start_utc=None,
            last_stop_utc=None,
            last_shutdown_status="NEVER_RUN",
            recovery_required=False,
            recovery_reason=None,
            last_processed_event_id=0,
            next_expected_event_id=1,
            last_submitted_order_event_id=None,
            open_position_count=0,
            open_order_count=0,
            last_checkpoint_id=None,
            last_checkpoint_utc=None,
        )
    )


def default_position_state() -> Dict[str, Any]:
    """Create the initial position state payload."""
    return asdict(
        PositionState(
            as_of_utc=utc_now_iso(),
            net_exposure_state="FLAT",
            positions=[],
            pending_orders=[],
        )
    )


def default_checkpoint() -> Dict[str, Any]:
    """Create the initial checkpoint payload."""
    return asdict(
        RecoveryCheckpoint(
            checkpoint_id="NONE",
            checkpoint_ts_utc=utc_now_iso(),
            session_id=None,
            checkpoint_reason="NO_CHECKPOINT_YET",
            shutdown_intent="NONE",
            execution_state="STOPPED",
            last_processed_event_id=0,
            next_expected_event_id=1,
            open_position_count=0,
            open_order_count=0,
            open_positions_digest=[],
            pending_orders_digest=[],
        )
    )


# ======================================================================================
# SECTION 5 - PERSISTENT STATE MANAGER
# ======================================================================================
# This is the core lesson build.
# It manages runtime state, position state, checkpointing, and recovery verdicts.
#
# IMPORTANT DESIGN CHOICE
# -----------------------
# A "namespace" is used so we can run separate demo scenarios safely.
# In real use, the bot could use one live namespace such as "main".
# ======================================================================================

class PersistentStateManager:
    """
    Local-first persistent state and recovery manager.

    WHY THIS CLASS EXISTS
    ---------------------
    The bot must be able to:
    - save its operational truth
    - save its exposure truth
    - save a restart checkpoint
    - evaluate whether restart is safe

    This class gives the course reference build a clean first version of that behaviour.
    """

    def __init__(self, namespace: str) -> None:
        self.namespace = namespace

        script_path = Path(__file__).resolve()
        self.project_root = script_path.parent
        self.runtime_root = self.project_root / "runtime"

        self.state_dir = self.runtime_root / "state" / namespace
        self.checkpoints_dir = self.runtime_root / "checkpoints" / namespace

        ensure_dir(self.state_dir)
        ensure_dir(self.checkpoints_dir)

        self.runtime_state_path = self.state_dir / "runtime_state.json"
        self.position_state_path = self.state_dir / "position_state.json"
        self.recovery_journal_path = self.checkpoints_dir / "recovery_journal.jsonl"
        self.recovery_checkpoint_path = self.checkpoints_dir / "recovery_checkpoint.json"
        self.recovery_verdict_path = self.checkpoints_dir / "recovery_verdict.json"

        # Ensure all required files exist.
        read_json_or_default(self.runtime_state_path, default_runtime_state())
        read_json_or_default(self.position_state_path, default_position_state())
        read_json_or_default(self.recovery_checkpoint_path, default_checkpoint())

    # ----------------------------------------------------------------------------------
    # SMALL INTERNAL HELPERS
    # ----------------------------------------------------------------------------------

    def _new_session_id(self) -> str:
        """Create a unique session ID."""
        return f"{self.namespace}-session-{utc_now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"

    def _new_checkpoint_id(self) -> str:
        """Create a unique checkpoint ID."""
        return f"{self.namespace}-checkpoint-{utc_now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"

    def _journal(self, event_type: str, message: str, context: Optional[Dict[str, Any]] = None) -> None:
        """
        Append one recovery journal row.

        WHY THIS EXISTS
        ---------------
        Recovery actions should leave their own small operational trail.
        This is not a substitute for Lesson 2 logging.
        It is a focused recovery journal for this lesson.
        """
        append_jsonl(
            self.recovery_journal_path,
            {
                "journal_ts_utc": utc_now_iso(),
                "namespace": self.namespace,
                "event_type": event_type,
                "message": message,
                "context": context or {},
            },
        )

    def load_runtime_state(self) -> Dict[str, Any]:
        """Load runtime state from disk."""
        return read_json_or_default(self.runtime_state_path, default_runtime_state())

    def save_runtime_state(self, state: Dict[str, Any]) -> None:
        """Save runtime state to disk."""
        write_json(self.runtime_state_path, state)

    def load_position_state(self) -> Dict[str, Any]:
        """Load position state from disk."""
        return read_json_or_default(self.position_state_path, default_position_state())

    def save_position_state(self, position_state: Dict[str, Any]) -> None:
        """Save position state to disk."""
        position_state["as_of_utc"] = utc_now_iso()

        # Keep a readable top-level exposure label aligned with the positions list.
        if position_state["positions"]:
            position_state["net_exposure_state"] = "OPEN_EXPOSURE"
        else:
            position_state["net_exposure_state"] = "FLAT"

        write_json(self.position_state_path, position_state)

    # ----------------------------------------------------------------------------------
    # STATE / SESSION CONTROL
    # ----------------------------------------------------------------------------------

    def start_session(self) -> None:
        """
        Start a new session.

        WHAT THIS DOES
        --------------
        - creates a new session ID
        - records the previous session ID
        - marks the runtime as RUNNING
        - sets execution state ACTIVE

        IMPORTANT
        ---------
        This method does not erase persistent state.
        That is the whole point of the lesson.
        """
        runtime_state = self.load_runtime_state()

        runtime_state["previous_session_id"] = runtime_state["current_session_id"]
        runtime_state["current_session_id"] = self._new_session_id()
        runtime_state["session_status"] = "RUNNING"
        runtime_state["execution_state"] = "ACTIVE"
        runtime_state["last_start_utc"] = utc_now_iso()

        self.save_runtime_state(runtime_state)

        self._journal(
            event_type="SESSION_STARTED",
            message="New runtime session started.",
            context={
                "session_id": runtime_state["current_session_id"],
            },
        )

    def record_processed_event(self, event_id: int, event_type: str, note: str = "") -> None:
        """
        Persist the last processed event boundary.

        WHY THIS EXISTS
        ---------------
        This is one of the most important protections in the whole lesson.

        It prevents the bot from restarting and blindly re-processing old events.

        RULE
        ----
        event_id must move forward strictly.
        """
        runtime_state = self.load_runtime_state()

        if event_id <= runtime_state["last_processed_event_id"]:
            raise ValueError(
                f"Event ID {event_id} is not forward-moving. "
                f"Last processed event ID is {runtime_state['last_processed_event_id']}."
            )

        runtime_state["last_processed_event_id"] = event_id
        runtime_state["next_expected_event_id"] = event_id + 1

        self.save_runtime_state(runtime_state)

        self._journal(
            event_type="EVENT_PROCESSED",
            message="Processed event boundary advanced.",
            context={
                "event_id": event_id,
                "event_type": event_type,
                "note": note,
            },
        )

    def submit_order(
        self,
        event_id: int,
        order_id: str,
        symbol: str,
        side: str,
        qty: float,
        requested_price: float,
    ) -> None:
        """
        Persist pending order state.

        WHY THIS EXISTS
        ---------------
        Recovery must know if an unresolved order existed before interruption.
        Forgetting pending orders is one of the fastest ways to create duplicate order risk.
        """
        runtime_state = self.load_runtime_state()
        position_state = self.load_position_state()

        if event_id <= runtime_state["last_processed_event_id"]:
            raise ValueError(
                f"Order event ID {event_id} is not forward-moving. "
                f"Last processed event ID is {runtime_state['last_processed_event_id']}."
            )

        pending_order = {
            "order_id": order_id,
            "symbol": symbol,
            "side": side,
            "qty": qty,
            "requested_price": requested_price,
            "order_status": "SUBMITTED",
            "submitted_event_id": event_id,
            "submitted_ts_utc": utc_now_iso(),
        }

        position_state["pending_orders"].append(pending_order)

        runtime_state["last_processed_event_id"] = event_id
        runtime_state["next_expected_event_id"] = event_id + 1
        runtime_state["last_submitted_order_event_id"] = event_id
        runtime_state["open_order_count"] = len(position_state["pending_orders"])

        self.save_position_state(position_state)
        self.save_runtime_state(runtime_state)

        self._journal(
            event_type="ORDER_SUBMITTED",
            message="Pending order state persisted.",
            context=pending_order,
        )

    def fill_order_into_position(
        self,
        order_id: str,
        trade_id: str,
        fill_price: float,
        stop_price: float,
        invalidation_price: float,
    ) -> None:
        """
        Convert a pending order into an open position snapshot.

        WHY THIS EXISTS
        ---------------
        The bot must persist exposure truth, not just order flow.

        WHAT THIS PREVENTS
        ------------------
        This prevents restart blindness where the system forgets it is holding exposure.
        """
        runtime_state = self.load_runtime_state()
        position_state = self.load_position_state()

        pending_orders = position_state["pending_orders"]
        matching = [o for o in pending_orders if o["order_id"] == order_id]

        if not matching:
            raise ValueError(f"No pending order found for order_id '{order_id}'.")

        order = matching[0]
        position_state["pending_orders"] = [o for o in pending_orders if o["order_id"] != order_id]

        position_snapshot = {
            "trade_id": trade_id,
            "source_order_id": order_id,
            "symbol": order["symbol"],
            "side": order["side"],
            "qty": order["qty"],
            "avg_entry_price": fill_price,
            "stop_price": stop_price,
            "invalidation_price": invalidation_price,
            "position_status": "OPEN",
            "opened_ts_utc": utc_now_iso(),
        }

        position_state["positions"].append(position_snapshot)

        runtime_state["open_order_count"] = len(position_state["pending_orders"])
        runtime_state["open_position_count"] = len(position_state["positions"])

        self.save_position_state(position_state)
        self.save_runtime_state(runtime_state)

        self._journal(
            event_type="ORDER_FILLED_INTO_POSITION",
            message="Pending order converted into an open position snapshot.",
            context=position_snapshot,
        )

    def pause_execution(self, reason: str) -> None:
        """
        Persist execution pause state.

        WHY THIS EXISTS
        ---------------
        If execution was paused for a safety reason before interruption,
        that pause state must survive restart review.
        """
        runtime_state = self.load_runtime_state()
        runtime_state["execution_state"] = "PAUSED"
        runtime_state["recovery_required"] = True
        runtime_state["recovery_reason"] = reason

        self.save_runtime_state(runtime_state)

        self._journal(
            event_type="EXECUTION_PAUSED",
            message="Execution state paused and persisted.",
            context={"reason": reason},
        )

    # ----------------------------------------------------------------------------------
    # CHECKPOINTING
    # ----------------------------------------------------------------------------------

    def create_checkpoint(self, checkpoint_reason: str, shutdown_intent: str = "NONE") -> Dict[str, Any]:
        """
        Create a recovery checkpoint snapshot.

        WHY THIS EXISTS
        ---------------
        Recovery should not depend on memory or on scanning every prior file first.
        A checkpoint gives the bot a deliberate restart anchor.

        shutdown_intent VALUES
        ----------------------
        NONE
        CLEAN_STOP_EXPECTED

        TRADING MEANING
        ---------------
        A checkpoint is the last known operational picture before restart review.
        """
        runtime_state = self.load_runtime_state()
        position_state = self.load_position_state()

        checkpoint = asdict(
            RecoveryCheckpoint(
                checkpoint_id=self._new_checkpoint_id(),
                checkpoint_ts_utc=utc_now_iso(),
                session_id=runtime_state["current_session_id"],
                checkpoint_reason=checkpoint_reason,
                shutdown_intent=shutdown_intent,
                execution_state=runtime_state["execution_state"],
                last_processed_event_id=runtime_state["last_processed_event_id"],
                next_expected_event_id=runtime_state["next_expected_event_id"],
                open_position_count=len(position_state["positions"]),
                open_order_count=len(position_state["pending_orders"]),
                open_positions_digest=position_state["positions"],
                pending_orders_digest=position_state["pending_orders"],
            )
        )

        write_json(self.recovery_checkpoint_path, checkpoint)

        runtime_state["last_checkpoint_id"] = checkpoint["checkpoint_id"]
        runtime_state["last_checkpoint_utc"] = checkpoint["checkpoint_ts_utc"]
        self.save_runtime_state(runtime_state)

        self._journal(
            event_type="CHECKPOINT_WRITTEN",
            message="Recovery checkpoint written.",
            context={
                "checkpoint_id": checkpoint["checkpoint_id"],
                "checkpoint_reason": checkpoint_reason,
                "shutdown_intent": shutdown_intent,
            },
        )

        return checkpoint

    # ----------------------------------------------------------------------------------
    # SHUTDOWN PATHS
    # ----------------------------------------------------------------------------------

    def clean_shutdown(self, reason: str) -> None:
        """
        Perform a clean shutdown.

        WHAT THIS DOES
        --------------
        - writes a deliberate checkpoint
        - marks the session STOPPED
        - marks shutdown status CLEAN
        - preserves whether later recovery review is still required

        IMPORTANT
        ---------
        Clean shutdown does NOT automatically mean safe blind resume.
        If open positions remain, later reconciliation is still required.
        """
        self.create_checkpoint(
            checkpoint_reason="PRE_CLEAN_SHUTDOWN_SNAPSHOT",
            shutdown_intent="CLEAN_STOP_EXPECTED",
        )

        runtime_state = self.load_runtime_state()
        position_state = self.load_position_state()

        runtime_state["session_status"] = "STOPPED"
        runtime_state["execution_state"] = "STOPPED"
        runtime_state["last_stop_utc"] = utc_now_iso()
        runtime_state["last_shutdown_status"] = "CLEAN"
        runtime_state["open_position_count"] = len(position_state["positions"])
        runtime_state["open_order_count"] = len(position_state["pending_orders"])

        if runtime_state["open_position_count"] > 0 or runtime_state["open_order_count"] > 0:
            runtime_state["recovery_required"] = True
            runtime_state["recovery_reason"] = (
                "Session ended cleanly but open exposure or unresolved orders remain."
            )
        else:
            runtime_state["recovery_required"] = False
            runtime_state["recovery_reason"] = None

        self.save_runtime_state(runtime_state)

        self._journal(
            event_type="CLEAN_SHUTDOWN",
            message="Session ended cleanly and state was persisted.",
            context={"reason": reason},
        )

    def dirty_interrupt(self, reason: str) -> None:
        """
        Simulate an unclean interruption.

        WHAT THIS DOES
        --------------
        - writes a last known heartbeat-style checkpoint
        - leaves session_status as RUNNING
        - marks last_shutdown_status as DIRTY
        - preserves unresolved state

        WHY THIS EXISTS
        ---------------
        This models the real-world case where the process dies before a clean stop.
        """
        self.create_checkpoint(
            checkpoint_reason="LAST_HEARTBEAT_BEFORE_INTERRUPT",
            shutdown_intent="NONE",
        )

        runtime_state = self.load_runtime_state()
        position_state = self.load_position_state()

        # We deliberately do NOT mark the session STOPPED.
        # Leaving it RUNNING tells the next restart review that the prior run did not end cleanly.
        runtime_state["last_shutdown_status"] = "DIRTY"
        runtime_state["execution_state"] = "UNKNOWN"
        runtime_state["open_position_count"] = len(position_state["positions"])
        runtime_state["open_order_count"] = len(position_state["pending_orders"])
        runtime_state["recovery_required"] = True
        runtime_state["recovery_reason"] = reason

        self.save_runtime_state(runtime_state)

        self._journal(
            event_type="DIRTY_INTERRUPT",
            message="Session interruption recorded without clean stop.",
            context={"reason": reason},
        )

    # ----------------------------------------------------------------------------------
    # RECOVERY VERDICT
    # ----------------------------------------------------------------------------------

    def evaluate_recovery(self) -> Dict[str, Any]:
        """
        Evaluate restart safety and export a recovery verdict.

        VERDICT RULES
        -------------
        SAFE_FRESH_START
            Never run before, no exposure, no unresolved state.

        SAFE_RESUME
            Clean stop, no open positions, no pending orders, sequence boundary known.

        RESUME_WITH_CAUTION
            Clean stop but open positions remain, or dirty stop with no exposure but review needed.

        RESUME_BLOCKED
            Dirty stop with unresolved orders or exposure, or clearly unsafe state.

        WHY THIS EXISTS
        ---------------
        Recovery should produce an explicit decision object before the bot resumes.
        """
        runtime_state = self.load_runtime_state()
        position_state = self.load_position_state()
        checkpoint = read_json_or_default(self.recovery_checkpoint_path, default_checkpoint())

        open_positions = len(position_state["positions"])
        open_orders = len(position_state["pending_orders"])

        dirty_shutdown_detected = (
            runtime_state["last_shutdown_status"] == "DIRTY"
            or runtime_state["session_status"] == "RUNNING"
        )

        verdict = ""
        safe_to_resume = False
        manual_review_required = False
        reason = ""
        required_actions: List[str] = []

        if (
            runtime_state["last_shutdown_status"] == "NEVER_RUN"
            and runtime_state["last_processed_event_id"] == 0
            and open_positions == 0
            and open_orders == 0
        ):
            verdict = "SAFE_FRESH_START"
            safe_to_resume = True
            manual_review_required = False
            reason = "No prior run history or unresolved exposure detected."
            required_actions = [
                "Start a new clean runtime session.",
                "Begin event processing from event ID 1.",
            ]

        elif (
            runtime_state["last_shutdown_status"] == "CLEAN"
            and runtime_state["session_status"] == "STOPPED"
            and open_positions == 0
            and open_orders == 0
        ):
            verdict = "SAFE_RESUME"
            safe_to_resume = True
            manual_review_required = False
            reason = "Previous session ended cleanly and no unresolved exposure remains."
            required_actions = [
                "Resume from the persisted next expected event ID.",
                "Start a new runtime session and continue normal operation.",
            ]

        elif (
            runtime_state["last_shutdown_status"] == "CLEAN"
            and runtime_state["session_status"] == "STOPPED"
            and open_orders == 0
            and open_positions > 0
        ):
            verdict = "RESUME_WITH_CAUTION"
            safe_to_resume = False
            manual_review_required = True
            reason = (
                "Previous session ended cleanly, but open positions remain and must be reconciled "
                "before active resume."
            )
            required_actions = [
                "Reconcile open positions against the current live/broker truth.",
                "Confirm stop and invalidation levels for each open position.",
                "Only resume active execution after reconciliation is complete.",
            ]

        elif dirty_shutdown_detected and (open_orders > 0 or open_positions > 0):
            verdict = "RESUME_BLOCKED"
            safe_to_resume = False
            manual_review_required = True
            reason = (
                "Dirty shutdown detected with unresolved pending orders or open exposure. "
                "Blind resume is unsafe."
            )
            required_actions = [
                "Do not auto-resume execution.",
                "Reconcile orders and positions against trusted external truth.",
                "Confirm the correct event boundary before restarting workflow processing.",
                "Manually clear or confirm unresolved operational state.",
            ]

        elif dirty_shutdown_detected and open_orders == 0 and open_positions == 0:
            verdict = "RESUME_WITH_CAUTION"
            safe_to_resume = False
            manual_review_required = True
            reason = (
                "Dirty shutdown detected, but no unresolved exposure remains. "
                "Operational review is still required before resume."
            )
            required_actions = [
                "Review logs and recovery journal for the interruption cause.",
                "Confirm event sequence continuity.",
                "Resume only after operator review is complete.",
            ]

        else:
            verdict = "RESUME_BLOCKED"
            safe_to_resume = False
            manual_review_required = True
            reason = "Recovery state is unclear or inconsistent."
            required_actions = [
                "Do not resume automatically.",
                "Inspect runtime state, position state, and checkpoint files manually.",
            ]

        verdict_payload = asdict(
            RecoveryVerdict(
                verdict_ts_utc=utc_now_iso(),
                namespace=self.namespace,
                verdict=verdict,
                safe_to_resume=safe_to_resume,
                manual_review_required=manual_review_required,
                dirty_shutdown_detected=dirty_shutdown_detected,
                reason=reason,
                required_actions=required_actions,
                resume_from_event_id=runtime_state["next_expected_event_id"],
                open_position_count=open_positions,
                open_order_count=open_orders,
                checkpoint_id=checkpoint.get("checkpoint_id"),
                runtime_state_path=str(self.runtime_state_path),
                position_state_path=str(self.position_state_path),
                checkpoint_path=str(self.recovery_checkpoint_path),
            )
        )

        write_json(self.recovery_verdict_path, verdict_payload)

        self._journal(
            event_type="RECOVERY_VERDICT_WRITTEN",
            message="Recovery verdict evaluated and written.",
            context={
                "verdict": verdict,
                "safe_to_resume": safe_to_resume,
                "manual_review_required": manual_review_required,
            },
        )

        return verdict_payload

    # ----------------------------------------------------------------------------------
    # DEMO RESET
    # ----------------------------------------------------------------------------------

    def reset_namespace_for_demo(self) -> None:
        """
        Reset only this namespace's demo files.

        IMPORTANT
        ---------
        This is a teaching helper for reproducible demos.
        It is not a production reset command.

        WHY IT EXISTS
        -------------
        Students should get the same lesson outputs each run when using the demo namespaces.
        """
        if self.state_dir.exists():
            shutil.rmtree(self.state_dir)
        if self.checkpoints_dir.exists():
            shutil.rmtree(self.checkpoints_dir)

        ensure_dir(self.state_dir)
        ensure_dir(self.checkpoints_dir)

        write_json(self.runtime_state_path, default_runtime_state())
        write_json(self.position_state_path, default_position_state())
        write_json(self.recovery_checkpoint_path, default_checkpoint())

    # ----------------------------------------------------------------------------------
    # REPORTING
    # ----------------------------------------------------------------------------------

    def print_summary(self, title: str, verdict: Dict[str, Any]) -> None:
        """
        Print a clean terminal summary for the scenario.

        WHY THIS EXISTS
        ---------------
        Students should see:
        - the verdict
        - the reason
        - the key counts
        - the file locations
        """
        runtime_state = self.load_runtime_state()

        divider = "=" * 100
        print(divider)
        print(title)
        print(divider)
        print(f"Namespace                  : {self.namespace}")
        print(f"Current session ID         : {runtime_state['current_session_id']}")
        print(f"Session status             : {runtime_state['session_status']}")
        print(f"Execution state            : {runtime_state['execution_state']}")
        print(f"Last shutdown status       : {runtime_state['last_shutdown_status']}")
        print(f"Recovery required flag     : {runtime_state['recovery_required']}")
        print(f"Last processed event ID    : {runtime_state['last_processed_event_id']}")
        print(f"Next expected event ID     : {runtime_state['next_expected_event_id']}")
        print(f"Open position count        : {runtime_state['open_position_count']}")
        print(f"Open order count           : {runtime_state['open_order_count']}")
        print()
        print(f"Recovery verdict           : {verdict['verdict']}")
        print(f"Safe to resume             : {verdict['safe_to_resume']}")
        print(f"Manual review required     : {verdict['manual_review_required']}")
        print(f"Dirty shutdown detected    : {verdict['dirty_shutdown_detected']}")
        print(f"Reason                     : {verdict['reason']}")
        print()
        print("Required actions")
        print("----------------")
        for action in verdict["required_actions"]:
            print(f"- {action}")
        print()
        print("Files")
        print("-----")
        print(f"Runtime state             : {self.runtime_state_path}")
        print(f"Position state            : {self.position_state_path}")
        print(f"Recovery checkpoint       : {self.recovery_checkpoint_path}")
        print(f"Recovery verdict          : {self.recovery_verdict_path}")
        print(f"Recovery journal          : {self.recovery_journal_path}")
        print(divider)


# ======================================================================================
# SECTION 6 - DEMO SCENARIOS
# ======================================================================================
# The lesson uses two explicit scenarios so the restart logic becomes obvious.
# ======================================================================================

def run_clean_restart_demo() -> Dict[str, Any]:
    """
    Scenario 1:
    Clean shutdown with an open position remaining.

    EXPECTED OUTCOME
    ----------------
    Recovery should NOT be a blind safe resume.
    It should be RESUME_WITH_CAUTION because the open position still needs reconciliation.
    """
    manager = PersistentStateManager(namespace="lesson3_clean_restart_demo")
    manager.reset_namespace_for_demo()

    manager.start_session()
    manager.record_processed_event(1001, "RENKO_BAR_CONFIRMED", "First confirmed bar processed.")
    manager.record_processed_event(1002, "SIGNAL_APPROVED", "Signal passed risk and was released.")
    manager.submit_order(
        event_id=1003,
        order_id="PSIM-3001",
        symbol="MES",
        side="BUY",
        qty=1,
        requested_price=5281.25,
    )
    manager.fill_order_into_position(
        order_id="PSIM-3001",
        trade_id="TRADE-7001",
        fill_price=5281.50,
        stop_price=5276.50,
        invalidation_price=5275.75,
    )
    manager.clean_shutdown("End of session with overnight position still open.")

    verdict = manager.evaluate_recovery()
    manager.print_summary("CLEAN RESTART DEMO - OPEN POSITION LEFT OVER", verdict)
    return verdict


def run_dirty_restart_demo() -> Dict[str, Any]:
    """
    Scenario 2:
    Dirty interruption with an unresolved pending order.

    EXPECTED OUTCOME
    ----------------
    Recovery should be RESUME_BLOCKED because the system cannot trust blind restart here.
    """
    manager = PersistentStateManager(namespace="lesson3_dirty_restart_demo")
    manager.reset_namespace_for_demo()

    manager.start_session()
    manager.record_processed_event(2001, "RENKO_BAR_CONFIRMED", "First confirmed bar processed.")
    manager.record_processed_event(2002, "SIGNAL_APPROVED", "Short signal passed risk.")
    manager.submit_order(
        event_id=2003,
        order_id="PSIM-4001",
        symbol="MNQ",
        side="SELL",
        qty=1,
        requested_price=18342.75,
    )
    manager.pause_execution("Execution paused after uncertainty during interruption window.")
    manager.dirty_interrupt("Process was interrupted before order acknowledgement state could be confirmed.")

    verdict = manager.evaluate_recovery()
    manager.print_summary("DIRTY RESTART DEMO - PENDING ORDER STATE UNRESOLVED", verdict)
    return verdict


# ======================================================================================
# SECTION 7 - MAIN FLOW
# ======================================================================================
# One clean command runs both scenarios.
# This makes the lesson easy to inspect and explain on camera.
# ======================================================================================

def main() -> None:
    """
    Run the lesson demo scenarios.

    WHAT THE STUDENT SHOULD DO AFTER RUNNING
    ----------------------------------------
    Inspect the files for both namespaces and compare:
    - runtime state
    - position state
    - checkpoint
    - verdict
    - journal

    That comparison teaches the lesson far better than theory alone.
    """
    run_clean_restart_demo()
    run_dirty_restart_demo()


if __name__ == "__main__":
    main()