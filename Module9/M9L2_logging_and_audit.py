#!/usr/bin/env python3
"""
MODULE 9 - LESSON 2
Build Logging and Audit Trails

WHAT THIS FILE DOES
-------------------
This file builds the reference logging layer for the bot's operations module.

It creates:
- system logs
- event logs
- trade logs
- error logs
- an append-only audit trail
- a session manifest

WHY THIS EXISTS
---------------
A bot that can trade but cannot explain itself is not operationally durable.

This lesson is about making the bot leave evidence.

That means:
- startup and shutdown become visible
- warnings become visible
- workflow decisions become visible
- order lifecycle activity becomes visible
- failures become visible
- later review becomes possible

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
- run a strategy
- persist full restart state
- perform recovery
- generate daily reports

Those come in later lessons.

This file does one job:
it creates a structured, durable logging spine.

REFERENCE DESIGN DECISIONS
--------------------------
- local-first
- append-only logging
- per-stream separation
- JSONL for machine-readable log records
- audit trail across streams
- session manifest for review
- non-destructive folder creation

WHY JSONL
---------
JSON Lines means one JSON object per line.

That gives us:
- append-friendly writes
- easy machine parsing later
- human-readable inspection
- one-event-per-line discipline

INPUTS
------
No required external inputs.

The script uses the folder containing this file as the project root.

OUTPUTS
-------
This script writes into runtime/logs/

It creates:
- runtime/logs/system/
- runtime/logs/event/
- runtime/logs/trade/
- runtime/logs/error/
- runtime/logs/audit/

It also creates:
- daily stream files
- one audit trail file
- one session manifest JSON

TEACHING NOTE
-------------
The demo flow in this file writes example entries so students can inspect the
difference between the log streams immediately.

LATER LESSON CONNECTIONS
------------------------
- Lesson 3 will rely on logging when discussing persistent state and recovery
- Lesson 4 will rely on logs when building daily reporting
- Lesson 6 will rely on logs when enforcing release discipline and stable ops review
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional
import json
import uuid


# ======================================================================================
# SECTION 1 - TIME HELPERS
# ======================================================================================
# Logging must be timestamped consistently.
# Using UTC prevents timezone confusion in machine-readable records.
# ======================================================================================

UTC = timezone.utc


def utc_now() -> datetime:
    """Return a timezone-aware UTC datetime object."""
    return datetime.now(UTC)


def utc_now_iso() -> str:
    """
    Return an ISO-like UTC timestamp string.

    EXAMPLE
    -------
    2026-03-25T20:15:30Z

    WHY THIS EXISTS
    ---------------
    Operational logs need a stable, easy-to-read timestamp format.
    """
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_date_str() -> str:
    """
    Return the current UTC date as YYYY-MM-DD.

    WHY THIS EXISTS
    ---------------
    The reference logging design uses daily file names.
    """
    return utc_now().strftime("%Y-%m-%d")


# ======================================================================================
# SECTION 2 - SIMPLE FILE HELPERS
# ======================================================================================
# Logging code should be boring and dependable.
# These helpers keep writes explicit and predictable.
# ======================================================================================

def ensure_dir(path: Path) -> None:
    """Create a directory if it does not already exist."""
    path.mkdir(parents=True, exist_ok=True)


def append_jsonl(path: Path, payload: Dict[str, Any]) -> None:
    """
    Append one JSON object as one line in a JSONL file.

    WHY THIS EXISTS
    ---------------
    JSONL keeps logs append-only and structured.
    Each line is one event record.

    WHAT PROBLEM IT PREVENTS
    ------------------------
    This prevents the common amateur pattern of dumping vague text into random files.
    """
    line = json.dumps(payload, ensure_ascii=False)
    with path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    """
    Write a formatted JSON file.

    WHY THIS EXISTS
    ---------------
    The session manifest is best stored as normal JSON because it is a single
    document rather than an append-only stream.
    """
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


# ======================================================================================
# SECTION 3 - RUNTIME PATHS
# ======================================================================================
# Lesson 1 created the operational scaffold.
# Lesson 2 now deepens the logs area by adding stream folders and real log files.
# ======================================================================================

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = SCRIPT_PATH.parent

RUNTIME_ROOT = PROJECT_ROOT / "runtime"
LOGS_ROOT = RUNTIME_ROOT / "logs"

SYSTEM_LOG_DIR = LOGS_ROOT / "system"
EVENT_LOG_DIR = LOGS_ROOT / "event"
TRADE_LOG_DIR = LOGS_ROOT / "trade"
ERROR_LOG_DIR = LOGS_ROOT / "error"
AUDIT_LOG_DIR = LOGS_ROOT / "audit"

for path in [RUNTIME_ROOT, LOGS_ROOT, SYSTEM_LOG_DIR, EVENT_LOG_DIR, TRADE_LOG_DIR, ERROR_LOG_DIR, AUDIT_LOG_DIR]:
    ensure_dir(path)


# ======================================================================================
# SECTION 4 - LOG STATUS / LEVEL CONSTANTS
# ======================================================================================
# Keeping controlled values makes later review easier and more reliable.
# ======================================================================================

VALID_LEVELS = {"INFO", "WARNING", "ERROR", "CRITICAL"}

VALID_TRADE_STATES = {
    "PROPOSED",
    "APPROVED",
    "SUBMITTED",
    "ACKNOWLEDGED",
    "PARTIALLY_FILLED",
    "FILLED",
    "REJECTED",
    "CANCELLED",
    "RECONCILED",
}

VALID_STREAMS = {"system", "event", "trade", "error", "audit"}


# ======================================================================================
# SECTION 5 - DATA SHAPES
# ======================================================================================
# These dataclasses make the log design explicit for the student.
# This is good operational teaching: visible structure beats hidden magic.
# ======================================================================================

@dataclass
class SessionInfo:
    """
    Describes the current run of the logger.

    WHY THIS EXISTS
    ---------------
    Logs should be tied to a session.
    That lets the operator answer:
    "Which run wrote this?"
    """
    session_id: str
    started_at_utc: str
    deployment_mode: str
    bot_name: str
    trading_mode: str


@dataclass
class StreamWriteSummary:
    """
    Counts how many entries each stream wrote this session.

    WHY THIS EXISTS
    ---------------
    This becomes part of the session manifest and terminal report.
    It gives the operator immediate feedback about what happened.
    """
    system_entries: int
    event_entries: int
    trade_entries: int
    error_entries: int
    audit_entries: int


@dataclass
class SessionManifest:
    """
    A single JSON document summarising this logging session.

    WHY THIS EXISTS
    ---------------
    The stream files contain the detailed rows.
    The session manifest gives the operator a clean session-level view:
    - when the session started
    - what files were touched
    - how many records were written
    """
    generated_at_utc: str
    session: Dict[str, Any]
    stream_files: Dict[str, str]
    write_counts: Dict[str, int]
    notes: List[str]


# ======================================================================================
# SECTION 6 - OPERATIONS LOGGER
# ======================================================================================
# This is the core lesson build.
# It creates a small logging engine that:
# - writes to separate stream files
# - mirrors significant entries into an audit trail
# - keeps per-session counters
# - exports a manifest
#
# IMPORTANT
# ---------
# This is intentionally explicit.
# Hidden logging frameworks are not good teaching for this course.
# ======================================================================================

class OperationsLogger:
    """
    Local-first structured logger for the course reference build.

    DESIGN GOALS
    ------------
    - obvious file locations
    - separate streams
    - append-only writes
    - machine-readable rows
    - human-reviewable outputs
    - session-linked records

    WHAT THIS CLASS DOES NOT DO
    ---------------------------
    - remote shipping
    - cloud log aggregation
    - retention policies
    - full persistence integration
    - alerting infrastructure

    Those belong to later operational upgrades, not the Lesson 2 reference path.
    """

    def __init__(
        self,
        bot_name: str = "RENKO_BOT_BUILD",
        deployment_mode: str = "LOCAL_FIRST",
        trading_mode: str = "PAPER_SIM_REFERENCE_PATH",
    ) -> None:
        self.session = SessionInfo(
            session_id=f"ops-{utc_now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}",
            started_at_utc=utc_now_iso(),
            deployment_mode=deployment_mode,
            bot_name=bot_name,
            trading_mode=trading_mode,
        )

        self.event_seq = 0
        self.audit_seq = 0

        self.write_counts = StreamWriteSummary(
            system_entries=0,
            event_entries=0,
            trade_entries=0,
            error_entries=0,
            audit_entries=0,
        )

        # Daily file names keep log review manageable.
        date_str = utc_date_str()

        self.system_log_path = SYSTEM_LOG_DIR / f"system_{date_str}.jsonl"
        self.event_log_path = EVENT_LOG_DIR / f"event_{date_str}.jsonl"
        self.trade_log_path = TRADE_LOG_DIR / f"trade_{date_str}.jsonl"
        self.error_log_path = ERROR_LOG_DIR / f"error_{date_str}.jsonl"
        self.audit_log_path = AUDIT_LOG_DIR / f"audit_{date_str}.jsonl"

        # One manifest per session gives a readable top-level view of the run.
        self.manifest_path = AUDIT_LOG_DIR / f"session_manifest_{self.session.session_id}.json"

    # ----------------------------------------------------------------------------------
    # INTERNAL BUILDERS
    # ----------------------------------------------------------------------------------

    def _next_event_seq(self) -> int:
        """
        Return the next session-local event sequence number.

        WHY THIS EXISTS
        ---------------
        This gives each row a clean, ordered sequence within the current run.

        IMPORTANT
        ---------
        This is session-local only.
        Global persistent event IDs are a Lesson 3 / recovery topic.
        """
        self.event_seq += 1
        return self.event_seq

    def _next_audit_seq(self) -> int:
        """
        Return the next audit sequence number for this session.
        """
        self.audit_seq += 1
        return self.audit_seq

    def _validate_level(self, level: str) -> None:
        """Reject invalid log levels early and explicitly."""
        if level not in VALID_LEVELS:
            raise ValueError(f"Invalid level '{level}'. Valid levels: {sorted(VALID_LEVELS)}")

    def _validate_trade_state(self, trade_state: str) -> None:
        """Reject invalid trade lifecycle states early and explicitly."""
        if trade_state not in VALID_TRADE_STATES:
            raise ValueError(
                f"Invalid trade_state '{trade_state}'. Valid trade states: {sorted(VALID_TRADE_STATES)}"
            )

    def _build_base_entry(
        self,
        stream: str,
        level: str,
        source: str,
        event_type: str,
        message: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Build the common part of every log entry.

        WHY THIS EXISTS
        ---------------
        Good structured logging is consistent.
        This prevents each stream from inventing its own random schema.

        COMMON QUESTIONS THIS ANSWERS
        -----------------------------
        - when did it happen?
        - which session wrote it?
        - what stream is it?
        - how severe was it?
        - which component wrote it?
        - what type of event was it?
        - what happened in plain English?
        """
        if stream not in VALID_STREAMS:
            raise ValueError(f"Invalid stream '{stream}'. Valid streams: {sorted(VALID_STREAMS)}")

        self._validate_level(level)

        return {
            "event_ts_utc": utc_now_iso(),
            "event_seq": self._next_event_seq(),
            "session_id": self.session.session_id,
            "bot_name": self.session.bot_name,
            "deployment_mode": self.session.deployment_mode,
            "trading_mode": self.session.trading_mode,
            "stream": stream,
            "level": level,
            "source": source,
            "event_type": event_type,
            "message": message,
            "context": context or {},
        }

    def _append_to_stream(self, stream: str, entry: Dict[str, Any]) -> Path:
        """
        Write the entry into the correct stream file and update counters.

        WHY THIS EXISTS
        ---------------
        This centralises stream routing and counter updates in one place.
        """
        stream_to_path = {
            "system": self.system_log_path,
            "event": self.event_log_path,
            "trade": self.trade_log_path,
            "error": self.error_log_path,
        }

        if stream not in stream_to_path:
            raise ValueError(f"Unsupported stream write target: {stream}")

        path = stream_to_path[stream]
        append_jsonl(path, entry)

        if stream == "system":
            self.write_counts.system_entries += 1
        elif stream == "event":
            self.write_counts.event_entries += 1
        elif stream == "trade":
            self.write_counts.trade_entries += 1
        elif stream == "error":
            self.write_counts.error_entries += 1

        return path

    def _write_audit_record(self, original_entry: Dict[str, Any], stream_path: Path) -> None:
        """
        Mirror a significant entry into the append-only audit trail.

        WHY THIS EXISTS
        ---------------
        The audit trail is the operator's evidence ledger.

        It records:
        - that a log event was written
        - which stream it was written to
        - which file received it
        - what kind of event it was

        WHAT PROBLEM IT PREVENTS
        ------------------------
        Later, when reconstructing an incident, the operator should not have to
        manually piece together whether important entries were emitted.
        """
        audit_entry = {
            "audit_ts_utc": utc_now_iso(),
            "audit_seq": self._next_audit_seq(),
            "session_id": self.session.session_id,
            "original_event_seq": original_entry["event_seq"],
            "original_stream": original_entry["stream"],
            "original_level": original_entry["level"],
            "source": original_entry["source"],
            "event_type": original_entry["event_type"],
            "message": original_entry["message"],
            "written_to_path": str(stream_path),
            "key_context": original_entry.get("context", {}),
        }
        append_jsonl(self.audit_log_path, audit_entry)
        self.write_counts.audit_entries += 1

    # ----------------------------------------------------------------------------------
    # PUBLIC LOGGING METHODS
    # ----------------------------------------------------------------------------------

    def log_system(
        self,
        level: str,
        source: str,
        event_type: str,
        message: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Write a system log entry.

        WHAT BELONGS HERE
        -----------------
        - startup
        - shutdown
        - runtime mode
        - health warnings
        - operational notices

        TRADING MEANING
        ---------------
        This stream tells the operator what the bot runtime itself was doing.
        """
        entry = self._build_base_entry(
            stream="system",
            level=level,
            source=source,
            event_type=event_type,
            message=message,
            context=context,
        )
        path = self._append_to_stream("system", entry)
        self._write_audit_record(entry, path)

    def log_event(
        self,
        level: str,
        source: str,
        event_type: str,
        message: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Write an event log entry.

        WHAT BELONGS HERE
        -----------------
        - signal approved
        - risk veto triggered
        - execution paused
        - position state changed
        - control action received

        TRADING MEANING
        ---------------
        This stream explains the bot's operational workflow and decision trail.
        """
        entry = self._build_base_entry(
            stream="event",
            level=level,
            source=source,
            event_type=event_type,
            message=message,
            context=context,
        )
        path = self._append_to_stream("event", entry)
        self._write_audit_record(entry, path)

    def log_trade(
        self,
        level: str,
        source: str,
        event_type: str,
        message: str,
        trade_state: str,
        symbol: str,
        side: str,
        qty: float,
        order_id: str,
        trade_id: Optional[str] = None,
        fill_price: Optional[float] = None,
        pnl_after_fill: Optional[float] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Write a trade log entry.

        WHAT BELONGS HERE
        -----------------
        - order submitted
        - acknowledged
        - partially filled
        - filled
        - rejected
        - cancelled
        - reconciled

        WHY TRADE-SPECIFIC FIELDS EXIST
        -------------------------------
        Trade review later needs structured keys such as:
        - symbol
        - side
        - qty
        - order_id
        - trade_id
        - trade_state
        - fill_price

        That is very different from a generic system warning.
        """
        self._validate_level(level)
        self._validate_trade_state(trade_state)

        merged_context = dict(context or {})
        merged_context.update(
            {
                "trade_state": trade_state,
                "symbol": symbol,
                "side": side,
                "qty": qty,
                "order_id": order_id,
                "trade_id": trade_id,
                "fill_price": fill_price,
                "pnl_after_fill": pnl_after_fill,
            }
        )

        entry = self._build_base_entry(
            stream="trade",
            level=level,
            source=source,
            event_type=event_type,
            message=message,
            context=merged_context,
        )
        path = self._append_to_stream("trade", entry)
        self._write_audit_record(entry, path)

    def log_error(
        self,
        level: str,
        source: str,
        event_type: str,
        message: str,
        exception_type: str,
        recoverable: bool,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Write an error log entry.

        WHAT BELONGS HERE
        -----------------
        - exceptions
        - broken assumptions
        - bad configuration
        - feed failures
        - adapter errors
        - execution failures

        WHY 'recoverable' MATTERS
        -------------------------
        Not every error should kill the bot.
        The operator needs to know whether the system treated this as:
        - recoverable
        - or session-fatal
        """
        merged_context = dict(context or {})
        merged_context.update(
            {
                "exception_type": exception_type,
                "recoverable": recoverable,
            }
        )

        entry = self._build_base_entry(
            stream="error",
            level=level,
            source=source,
            event_type=event_type,
            message=message,
            context=merged_context,
        )
        path = self._append_to_stream("error", entry)
        self._write_audit_record(entry, path)

    # ----------------------------------------------------------------------------------
    # MANIFEST / REPORTING METHODS
    # ----------------------------------------------------------------------------------

    def export_session_manifest(self) -> Path:
        """
        Export a single JSON manifest for this logger session.

        WHY THIS EXISTS
        ---------------
        The stream files are the detailed evidence.
        The manifest is the top-level session summary.

        This helps the operator answer:
        - what files were touched?
        - how many rows were written?
        - what run produced them?
        """
        manifest = SessionManifest(
            generated_at_utc=utc_now_iso(),
            session=asdict(self.session),
            stream_files={
                "system_log_path": str(self.system_log_path),
                "event_log_path": str(self.event_log_path),
                "trade_log_path": str(self.trade_log_path),
                "error_log_path": str(self.error_log_path),
                "audit_log_path": str(self.audit_log_path),
            },
            write_counts=asdict(self.write_counts),
            notes=[
                "This manifest was created by Module 9 Lesson 2.",
                "Daily stream files contain detailed row-level records.",
                "The audit file contains append-only cross-stream evidence entries.",
            ],
        )
        write_json(self.manifest_path, asdict(manifest))
        return self.manifest_path

    def print_terminal_summary(self) -> None:
        """
        Print a clean human-readable summary.

        WHY THIS EXISTS
        ---------------
        Students should see the logging layer both:
        - in files
        - and in the terminal

        The terminal summary gives immediate confirmation that the logging engine worked.
        """
        divider = "=" * 100
        print(divider)
        print("MODULE 9 LESSON 2 - LOGGING AND AUDIT SUMMARY")
        print(divider)
        print(f"Session ID           : {self.session.session_id}")
        print(f"Started at UTC       : {self.session.started_at_utc}")
        print(f"Deployment mode      : {self.session.deployment_mode}")
        print(f"Trading mode         : {self.session.trading_mode}")
        print()

        print("STREAM FILES")
        print("-" * 12)
        print(f"System log           : {self.system_log_path}")
        print(f"Event log            : {self.event_log_path}")
        print(f"Trade log            : {self.trade_log_path}")
        print(f"Error log            : {self.error_log_path}")
        print(f"Audit trail          : {self.audit_log_path}")
        print(f"Session manifest     : {self.manifest_path}")
        print()

        print("WRITE COUNTS")
        print("-" * 12)
        print(f"System entries       : {self.write_counts.system_entries}")
        print(f"Event entries        : {self.write_counts.event_entries}")
        print(f"Trade entries        : {self.write_counts.trade_entries}")
        print(f"Error entries        : {self.write_counts.error_entries}")
        print(f"Audit entries        : {self.write_counts.audit_entries}")
        print(divider)

    # ----------------------------------------------------------------------------------
    # DEMO FLOW
    # ----------------------------------------------------------------------------------

    def run_demo_flow(self) -> None:
        """
        Write a small set of example log entries.

        WHY THIS EXISTS
        ---------------
        This lesson is easier to understand when the student can inspect real files
        immediately after running the script.

        DEMO DESIGN
        -----------
        The demo is intentionally small and operationally realistic:
        - startup recorded in system log
        - strategy/risk approval recorded in event log
        - order lifecycle recorded in trade log
        - recoverable failure recorded in error log
        - shutdown recorded in system log

        This shows the difference between the streams clearly.
        """
        # System start
        self.log_system(
            level="INFO",
            source="operations.bootstrap",
            event_type="BOT_STARTUP",
            message="Bot runtime session started.",
            context={
                "mode": "paper_sim",
                "environment": "local_first",
                "operator_action": "manual_run",
            },
        )

        # Event: strategy / risk workflow milestone
        self.log_event(
            level="INFO",
            source="workflow.router",
            event_type="SIGNAL_APPROVED_FOR_EXECUTION",
            message="Signal passed risk checks and was released to execution.",
            context={
                "symbol": "MES",
                "signal_side": "LONG",
                "signal_source": "renko_ma_stoch",
                "risk_verdict": "APPROVED",
            },
        )

        # Trade: submitted
        self.log_trade(
            level="INFO",
            source="execution.paper_sim",
            event_type="ORDER_SUBMITTED",
            message="PaperSim submitted a buy order.",
            trade_state="SUBMITTED",
            symbol="MES",
            side="BUY",
            qty=1,
            order_id="PSIM-1001",
            trade_id="TRADE-5001",
            fill_price=None,
            pnl_after_fill=None,
            context={
                "requested_entry_price": 5280.25,
                "broker_adapter": "paper_sim",
            },
        )

        # Trade: acknowledged
        self.log_trade(
            level="INFO",
            source="execution.paper_sim",
            event_type="ORDER_ACKNOWLEDGED",
            message="PaperSim acknowledged the submitted order.",
            trade_state="ACKNOWLEDGED",
            symbol="MES",
            side="BUY",
            qty=1,
            order_id="PSIM-1001",
            trade_id="TRADE-5001",
            fill_price=None,
            pnl_after_fill=None,
            context={
                "queue_position": "simulated_immediate",
            },
        )

        # Trade: filled
        self.log_trade(
            level="INFO",
            source="execution.paper_sim",
            event_type="ORDER_FILLED",
            message="PaperSim filled the order and opened the position.",
            trade_state="FILLED",
            symbol="MES",
            side="BUY",
            qty=1,
            order_id="PSIM-1001",
            trade_id="TRADE-5001",
            fill_price=5280.50,
            pnl_after_fill=0.00,
            context={
                "slippage_points": 0.25,
                "position_state_after_fill": "OPEN_LONG",
            },
        )

        # Event: position state change
        self.log_event(
            level="INFO",
            source="position.manager",
            event_type="POSITION_STATE_UPDATED",
            message="Position manager recorded the new open long state.",
            context={
                "symbol": "MES",
                "position_state": "OPEN_LONG",
                "qty": 1,
                "average_entry_price": 5280.50,
            },
        )

        # Error: recoverable failure example
        self.log_error(
            level="ERROR",
            source="data.feed_monitor",
            event_type="PRICE_FEED_TIMEOUT",
            message="Market data heartbeat was missed beyond the allowed threshold.",
            exception_type="TimeoutError",
            recoverable=True,
            context={
                "symbol": "MES",
                "missed_heartbeats": 3,
                "execution_state": "PAUSED_PENDING_FEED_RECOVERY",
            },
        )

        # System: warning / pause notice
        self.log_system(
            level="WARNING",
            source="safety.guard",
            event_type="EXECUTION_PAUSED",
            message="Execution was paused after the feed timeout warning.",
            context={
                "pause_reason": "feed_health_breach",
                "manual_reset_required": False,
            },
        )

        # System: shutdown
        self.log_system(
            level="INFO",
            source="operations.bootstrap",
            event_type="BOT_SHUTDOWN",
            message="Bot runtime session ended cleanly after demo flow.",
            context={
                "shutdown_reason": "demo_complete",
            },
        )


# ======================================================================================
# SECTION 7 - MAIN SCRIPT FLOW
# ======================================================================================
# This keeps the lesson easy to run:
# 1) build logger
# 2) write demo log rows
# 3) export the session manifest
# 4) print a readable summary
# ======================================================================================

def main() -> None:
    """
    Main lesson flow.

    WHY THIS FLOW IS CORRECT
    ------------------------
    The student should be able to run one command and immediately inspect:
    - stream files
    - audit trail
    - session manifest
    - terminal summary

    That makes the lesson concrete very quickly.
    """
    logger = OperationsLogger()
    logger.run_demo_flow()
    logger.export_session_manifest()
    logger.print_terminal_summary()


if __name__ == "__main__":
    main()