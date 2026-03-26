#!/usr/bin/env python3
"""
MODULE 9 - LESSON 4
Build Daily Reporting

WHAT THIS FILE DOES
-------------------
This file builds the reference daily reporting layer for the bot's operations module.

It does four main jobs:

1) Creates two self-contained demo namespaces:
   - a controlled green day
   - an operationally messy day

2) Writes persisted source evidence for each namespace:
   - system logs
   - event logs
   - trade logs
   - error logs
   - runtime state
   - position state

3) Builds a daily report from that persisted evidence.

4) Exports:
   - one machine-readable JSON report
   - one human-readable text report
   - one terminal summary

WHY THIS EXISTS
---------------
A trading bot should not end the day with only raw logs and loose memory.

It should produce a report that answers:
- what happened today
- what money was made or lost
- how many trades really closed
- whether risk controls were active
- whether errors or pauses occurred
- whether the day ended in a trustworthy operational state

That is why daily reporting belongs in the operations layer.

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

THIS FILE DOES NOT
------------------
- mark to market a live book
- reconcile against a broker API
- run a live trading session
- replace a portfolio accounting system

This lesson builds the local-first reference path:
- read persisted evidence
- summarise the day
- output both machine-readable and human-readable reports

TEACHING DESIGN
---------------
The script uses two demo days so the student can compare outcomes:

1) GREEN DAY DEMO
   - profitable net day
   - clean shutdown
   - flat at end of day
   - no serious operational damage

2) PROBLEM DAY DEMO
   - losing / messy operational day
   - pause event
   - errors present
   - dirty shutdown
   - open exposure and unresolved order state
   - manual review required

IMPORTANT PRINCIPLE
-------------------
The daily report should not just say whether the bot made money.
It should say whether the day was controlled, explainable, and trustworthy.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import json
import shutil


# ======================================================================================
# SECTION 1 - TIME HELPERS
# ======================================================================================
# Daily reporting depends on stable timestamps and file naming.
# UTC is used consistently so the report remains machine-readable and unambiguous.
# ======================================================================================

UTC = timezone.utc


def utc_now() -> datetime:
    """Return a timezone-aware UTC datetime object."""
    return datetime.now(UTC)


def utc_now_iso() -> str:
    """
    Return a stable UTC timestamp string.

    EXAMPLE
    -------
    2026-03-25T21:15:00Z

    WHY THIS EXISTS
    ---------------
    Reports, state snapshots, and generated files should all use a consistent format.
    """
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


# ======================================================================================
# SECTION 2 - FILE HELPERS
# ======================================================================================
# Operational code should be boring, readable, and predictable.
# These helpers keep the script explicit and easy to inspect.
# ======================================================================================

def ensure_dir(path: Path) -> None:
    """Create a directory if it does not already exist."""
    path.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    """
    Write a JSON file in readable format.

    WHY THIS EXISTS
    ---------------
    Reports and state files should be easy for students to inspect directly.
    """
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def read_json(path: Path) -> Dict[str, Any]:
    """Read a JSON file from disk."""
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def append_jsonl(path: Path, payload: Dict[str, Any]) -> None:
    """
    Append one JSON object as one JSONL row.

    WHY THIS EXISTS
    ---------------
    The report reads persisted evidence from append-style stream files.
    """
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    """
    Read a JSONL file into a list of dictionaries.

    WHY THIS EXISTS
    ---------------
    The reporting layer needs to inspect each operational row from each stream.
    """
    if not path.exists():
        return []

    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            rows.append(json.loads(stripped))
    return rows


# ======================================================================================
# SECTION 3 - DATACLASSES FOR REPORT STRUCTURE
# ======================================================================================
# These dataclasses make the daily report schema explicit.
# This is important teaching: the student should see clearly what a report contains.
# ======================================================================================

@dataclass
class PnLSummary:
    gross_realized_pnl: float
    total_fees: float
    net_realized_pnl: float
    closed_trade_count: int
    winning_trade_count: int
    losing_trade_count: int
    breakeven_trade_count: int
    win_rate_pct: float
    avg_win: float
    avg_loss: float
    largest_win: float
    largest_loss: float
    profit_factor: Optional[float]


@dataclass
class TradeSummary:
    submitted_orders: int
    acknowledged_orders: int
    filled_events: int
    rejected_orders: int
    cancelled_orders: int
    reconciled_events: int
    symbols_traded: List[str]
    closed_trade_ids: List[str]
    open_trade_ids: List[str]


@dataclass
class RiskSummary:
    signals_approved_count: int
    risk_veto_count: int
    size_clipped_count: int
    invalidation_rule_block_count: int
    avg_declared_risk_amount: float
    max_declared_risk_amount: float


@dataclass
class ErrorSummary:
    error_count: int
    critical_error_count: int
    recoverable_error_count: int
    fatal_error_count: int
    distinct_error_types: List[str]


@dataclass
class OperationsSummary:
    startup_count: int
    shutdown_count: int
    execution_pause_count: int
    dirty_shutdown_detected: bool
    recovery_required: bool
    report_trust_status: str


@dataclass
class EndOfDayState:
    session_status: str
    execution_state: str
    last_shutdown_status: str
    last_processed_event_id: int
    next_expected_event_id: int
    net_exposure_state: str
    open_position_count: int
    open_order_count: int


@dataclass
class DailyReport:
    generated_at_utc: str
    namespace: str
    report_date: str
    pnl_summary: Dict[str, Any]
    trade_summary: Dict[str, Any]
    risk_summary: Dict[str, Any]
    error_summary: Dict[str, Any]
    operations_summary: Dict[str, Any]
    end_of_day_state: Dict[str, Any]
    manual_review_flags: List[str]
    source_files: Dict[str, str]


# ======================================================================================
# SECTION 4 - PATH MODEL
# ======================================================================================
# The lesson uses self-contained demo namespaces so the student can inspect two
# complete reporting scenarios without colliding with earlier lesson files.
# ======================================================================================

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = SCRIPT_PATH.parent

RUNTIME_ROOT = PROJECT_ROOT / "runtime"
DEMO_INPUTS_ROOT = RUNTIME_ROOT / "reporting_inputs"
DAILY_REPORTS_ROOT = RUNTIME_ROOT / "reports" / "daily"

ensure_dir(DEMO_INPUTS_ROOT)
ensure_dir(DAILY_REPORTS_ROOT)


# ======================================================================================
# SECTION 5 - LOW-LEVEL LOG ENTRY BUILDERS
# ======================================================================================
# These builders keep the demo data aligned with the logging approach already taught.
# The report is therefore built from realistic-looking persisted evidence.
# ======================================================================================

def build_base_log_entry(
    stream: str,
    event_ts_utc: str,
    session_id: str,
    level: str,
    source: str,
    event_type: str,
    message: str,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Build one structured log row.

    WHY THIS EXISTS
    ---------------
    A daily report is only as good as the evidence it reads.
    So even the demo data uses a consistent structure.

    INPUTS
    ------
    stream       : system / event / trade / error
    event_ts_utc : stable timestamp
    session_id   : session identity for the run
    level        : INFO / WARNING / ERROR / CRITICAL
    source       : component name
    event_type   : machine-friendly event name
    message      : human-friendly summary
    context      : structured extra details

    OUTPUT
    ------
    One log dictionary suitable for JSONL append.
    """
    return {
        "event_ts_utc": event_ts_utc,
        "session_id": session_id,
        "bot_name": "RENKO_BOT_BUILD",
        "deployment_mode": "LOCAL_FIRST",
        "trading_mode": "PAPER_SIM_REFERENCE_PATH",
        "stream": stream,
        "level": level,
        "source": source,
        "event_type": event_type,
        "message": message,
        "context": context or {},
    }


# ======================================================================================
# SECTION 6 - DEMO NAMESPACE CREATION
# ======================================================================================
# The lesson creates two demo namespaces:
# - a green day
# - a messy day
#
# This gives the student immediate contrast between:
# - a financially and operationally clean day
# - a day that requires manual review
# ======================================================================================

def reset_demo_namespace(namespace_root: Path) -> None:
    """
    Reset a demo namespace completely.

    WHY THIS EXISTS
    ---------------
    This keeps the lesson reproducible.
    Every run should regenerate the same demo evidence.

    IMPORTANT
    ---------
    This is a lesson demo helper, not a production reset command.
    """
    if namespace_root.exists():
        shutil.rmtree(namespace_root)
    ensure_dir(namespace_root)


def create_demo_namespace_green(namespace: str, report_date: str) -> Tuple[Path, Path, Path]:
    """
    Create a controlled, profitable demo day.

    EXPECTED REPORT OUTCOME
    -----------------------
    - positive net realized P&L
    - clean shutdown
    - flat at end of day
    - low operational concern
    - trust status should be TRUSTED or at most mild CAUTION
    """
    namespace_root = DEMO_INPUTS_ROOT / namespace
    reset_demo_namespace(namespace_root)

    logs_root = namespace_root / "logs"
    state_root = namespace_root / "state"
    reports_root = DAILY_REPORTS_ROOT / namespace

    system_dir = logs_root / "system"
    event_dir = logs_root / "event"
    trade_dir = logs_root / "trade"
    error_dir = logs_root / "error"

    for path in [system_dir, event_dir, trade_dir, error_dir, state_root, reports_root]:
        ensure_dir(path)

    session_id = f"{namespace}-session-001"

    system_path = system_dir / f"system_{report_date}.jsonl"
    event_path = event_dir / f"event_{report_date}.jsonl"
    trade_path = trade_dir / f"trade_{report_date}.jsonl"
    error_path = error_dir / f"error_{report_date}.jsonl"

    # --------------------------------------------------------------------------
    # SYSTEM LOGS
    # --------------------------------------------------------------------------
    # These describe the overall runtime posture of the day.
    # --------------------------------------------------------------------------
    append_jsonl(
        system_path,
        build_base_log_entry(
            stream="system",
            event_ts_utc=f"{report_date}T13:30:00Z",
            session_id=session_id,
            level="INFO",
            source="operations.bootstrap",
            event_type="BOT_STARTUP",
            message="Bot runtime session started.",
            context={"mode": "paper_sim"},
        ),
    )

    append_jsonl(
        system_path,
        build_base_log_entry(
            stream="system",
            event_ts_utc=f"{report_date}T20:00:00Z",
            session_id=session_id,
            level="INFO",
            source="operations.shutdown",
            event_type="BOT_SHUTDOWN",
            message="Bot runtime session ended cleanly.",
            context={"shutdown_reason": "scheduled_end_of_day"},
        ),
    )

    # --------------------------------------------------------------------------
    # EVENT LOGS
    # --------------------------------------------------------------------------
    # These show workflow milestones and risk-layer behaviour.
    # --------------------------------------------------------------------------
    append_jsonl(
        event_path,
        build_base_log_entry(
            stream="event",
            event_ts_utc=f"{report_date}T14:05:00Z",
            session_id=session_id,
            level="INFO",
            source="workflow.router",
            event_type="SIGNAL_APPROVED_FOR_EXECUTION",
            message="Long signal approved for MES.",
            context={"symbol": "MES", "trade_id": "TRADE-G-001", "risk_amount": 250.0},
        ),
    )

    append_jsonl(
        event_path,
        build_base_log_entry(
            stream="event",
            event_ts_utc=f"{report_date}T15:22:00Z",
            session_id=session_id,
            level="INFO",
            source="workflow.router",
            event_type="SIGNAL_APPROVED_FOR_EXECUTION",
            message="Short signal approved for MNQ.",
            context={"symbol": "MNQ", "trade_id": "TRADE-G-002", "risk_amount": 180.0},
        ),
    )

    append_jsonl(
        event_path,
        build_base_log_entry(
            stream="event",
            event_ts_utc=f"{report_date}T16:10:00Z",
            session_id=session_id,
            level="WARNING",
            source="risk.layer",
            event_type="RISK_VETO",
            message="A lower-quality setup was blocked by the risk layer.",
            context={"symbol": "MES", "reason": "late_session_signal"},
        ),
    )

    # --------------------------------------------------------------------------
    # TRADE LOGS
    # --------------------------------------------------------------------------
    # These rows are the financial truth source for the daily P&L report.
    #
    # IMPORTANT DESIGN CHOICE
    # -----------------------
    # The report calculates realized trade outcome from:
    # - realized_pnl_delta
    # - fee_delta
    # aggregated by trade_id
    #
    # Entry fills normally have realized_pnl_delta = 0
    # Exit / close rows carry the actual realized P&L.
    # --------------------------------------------------------------------------
    trade_rows = [
        # Trade G-001 lifecycle
        build_base_log_entry(
            "trade", f"{report_date}T14:05:05Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_SUBMITTED", "MES long order submitted.",
            {
                "trade_state": "SUBMITTED",
                "symbol": "MES",
                "side": "BUY",
                "qty": 1,
                "order_id": "PSIM-G-001-A",
                "trade_id": "TRADE-G-001",
                "fill_price": None,
                "realized_pnl_delta": 0.0,
                "fee_delta": 0.0,
                "trade_closed": False,
            }
        ),
        build_base_log_entry(
            "trade", f"{report_date}T14:05:06Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_ACKNOWLEDGED", "MES long order acknowledged.",
            {
                "trade_state": "ACKNOWLEDGED",
                "symbol": "MES",
                "side": "BUY",
                "qty": 1,
                "order_id": "PSIM-G-001-A",
                "trade_id": "TRADE-G-001",
                "fill_price": None,
                "realized_pnl_delta": 0.0,
                "fee_delta": 0.0,
                "trade_closed": False,
            }
        ),
        build_base_log_entry(
            "trade", f"{report_date}T14:05:10Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_FILLED", "MES entry order filled.",
            {
                "trade_state": "FILLED",
                "symbol": "MES",
                "side": "BUY",
                "qty": 1,
                "order_id": "PSIM-G-001-A",
                "trade_id": "TRADE-G-001",
                "fill_price": 5280.50,
                "realized_pnl_delta": 0.0,
                "fee_delta": 2.40,
                "trade_closed": False,
                "position_status_after_event": "OPEN",
            }
        ),
        build_base_log_entry(
            "trade", f"{report_date}T14:39:10Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_FILLED", "MES exit order filled and trade closed.",
            {
                "trade_state": "FILLED",
                "symbol": "MES",
                "side": "SELL",
                "qty": 1,
                "order_id": "PSIM-G-001-B",
                "trade_id": "TRADE-G-001",
                "fill_price": 5283.50,
                "realized_pnl_delta": 150.0,
                "fee_delta": 2.40,
                "trade_closed": True,
                "position_status_after_event": "CLOSED",
            }
        ),
        # Trade G-002 lifecycle
        build_base_log_entry(
            "trade", f"{report_date}T15:22:05Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_SUBMITTED", "MNQ short order submitted.",
            {
                "trade_state": "SUBMITTED",
                "symbol": "MNQ",
                "side": "SELL",
                "qty": 1,
                "order_id": "PSIM-G-002-A",
                "trade_id": "TRADE-G-002",
                "fill_price": None,
                "realized_pnl_delta": 0.0,
                "fee_delta": 0.0,
                "trade_closed": False,
            }
        ),
        build_base_log_entry(
            "trade", f"{report_date}T15:22:06Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_ACKNOWLEDGED", "MNQ short order acknowledged.",
            {
                "trade_state": "ACKNOWLEDGED",
                "symbol": "MNQ",
                "side": "SELL",
                "qty": 1,
                "order_id": "PSIM-G-002-A",
                "trade_id": "TRADE-G-002",
                "fill_price": None,
                "realized_pnl_delta": 0.0,
                "fee_delta": 0.0,
                "trade_closed": False,
            }
        ),
        build_base_log_entry(
            "trade", f"{report_date}T15:22:09Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_FILLED", "MNQ entry order filled.",
            {
                "trade_state": "FILLED",
                "symbol": "MNQ",
                "side": "SELL",
                "qty": 1,
                "order_id": "PSIM-G-002-A",
                "trade_id": "TRADE-G-002",
                "fill_price": 18340.25,
                "realized_pnl_delta": 0.0,
                "fee_delta": 2.40,
                "trade_closed": False,
                "position_status_after_event": "OPEN",
            }
        ),
        build_base_log_entry(
            "trade", f"{report_date}T16:02:10Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_FILLED", "MNQ exit order filled and trade closed.",
            {
                "trade_state": "FILLED",
                "symbol": "MNQ",
                "side": "BUY",
                "qty": 1,
                "order_id": "PSIM-G-002-B",
                "trade_id": "TRADE-G-002",
                "fill_price": 18338.45,
                "realized_pnl_delta": 90.0,
                "fee_delta": 2.40,
                "trade_closed": True,
                "position_status_after_event": "CLOSED",
            }
        ),
        build_base_log_entry(
            "trade", f"{report_date}T16:02:11Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_RECONCILED", "Trade state reconciled after close.",
            {
                "trade_state": "RECONCILED",
                "symbol": "MNQ",
                "side": "BUY",
                "qty": 1,
                "order_id": "PSIM-G-002-B",
                "trade_id": "TRADE-G-002",
                "fill_price": 18338.45,
                "realized_pnl_delta": 0.0,
                "fee_delta": 0.0,
                "trade_closed": True,
            }
        ),
    ]

    for row in trade_rows:
        append_jsonl(trade_path, row)

    # --------------------------------------------------------------------------
    # ERROR LOGS
    # --------------------------------------------------------------------------
    # Green day intentionally has no error rows.
    # That allows the trust status to stay clean.
    # --------------------------------------------------------------------------

    runtime_state = {
        "state_version": "module9_lesson4_v1",
        "bot_name": "RENKO_BOT_BUILD",
        "deployment_mode": "LOCAL_FIRST",
        "trading_mode": "PAPER_SIM_REFERENCE_PATH",
        "current_session_id": session_id,
        "previous_session_id": None,
        "session_status": "STOPPED",
        "execution_state": "STOPPED",
        "last_start_utc": f"{report_date}T13:30:00Z",
        "last_stop_utc": f"{report_date}T20:00:00Z",
        "last_shutdown_status": "CLEAN",
        "recovery_required": False,
        "recovery_reason": None,
        "last_processed_event_id": 1010,
        "next_expected_event_id": 1011,
        "last_submitted_order_event_id": 1008,
        "open_position_count": 0,
        "open_order_count": 0,
        "last_checkpoint_id": "green-checkpoint-001",
        "last_checkpoint_utc": f"{report_date}T20:00:00Z",
    }

    position_state = {
        "as_of_utc": f"{report_date}T20:00:00Z",
        "net_exposure_state": "FLAT",
        "positions": [],
        "pending_orders": [],
    }

    write_json(state_root / "runtime_state.json", runtime_state)
    write_json(state_root / "position_state.json", position_state)

    return logs_root, state_root, reports_root


def create_demo_namespace_problem(namespace: str, report_date: str) -> Tuple[Path, Path, Path]:
    """
    Create an operationally messy demo day.

    EXPECTED REPORT OUTCOME
    -----------------------
    - weaker / negative day
    - errors present
    - pause events present
    - dirty shutdown detected
    - unresolved state remains
    - manual review required
    """
    namespace_root = DEMO_INPUTS_ROOT / namespace
    reset_demo_namespace(namespace_root)

    logs_root = namespace_root / "logs"
    state_root = namespace_root / "state"
    reports_root = DAILY_REPORTS_ROOT / namespace

    system_dir = logs_root / "system"
    event_dir = logs_root / "event"
    trade_dir = logs_root / "trade"
    error_dir = logs_root / "error"

    for path in [system_dir, event_dir, trade_dir, error_dir, state_root, reports_root]:
        ensure_dir(path)

    session_id = f"{namespace}-session-001"

    system_path = system_dir / f"system_{report_date}.jsonl"
    event_path = event_dir / f"event_{report_date}.jsonl"
    trade_path = trade_dir / f"trade_{report_date}.jsonl"
    error_path = error_dir / f"error_{report_date}.jsonl"

    # --------------------------------------------------------------------------
    # SYSTEM LOGS
    # --------------------------------------------------------------------------
    append_jsonl(
        system_path,
        build_base_log_entry(
            stream="system",
            event_ts_utc=f"{report_date}T13:30:00Z",
            session_id=session_id,
            level="INFO",
            source="operations.bootstrap",
            event_type="BOT_STARTUP",
            message="Bot runtime session started.",
            context={"mode": "paper_sim"},
        ),
    )

    append_jsonl(
        system_path,
        build_base_log_entry(
            stream="system",
            event_ts_utc=f"{report_date}T15:48:00Z",
            session_id=session_id,
            level="WARNING",
            source="safety.guard",
            event_type="EXECUTION_PAUSED",
            message="Execution was paused after feed instability and adapter uncertainty.",
            context={"pause_reason": "feed_health_breach"},
        ),
    )

    # Intentionally no clean BOT_SHUTDOWN row here.
    # That helps simulate a dirtier operational end to the session.

    # --------------------------------------------------------------------------
    # EVENT LOGS
    # --------------------------------------------------------------------------
    append_jsonl(
        event_path,
        build_base_log_entry(
            stream="event",
            event_ts_utc=f"{report_date}T14:02:00Z",
            session_id=session_id,
            level="INFO",
            source="workflow.router",
            event_type="SIGNAL_APPROVED_FOR_EXECUTION",
            message="Long signal approved for MES.",
            context={"symbol": "MES", "trade_id": "TRADE-P-001", "risk_amount": 250.0},
        ),
    )

    append_jsonl(
        event_path,
        build_base_log_entry(
            stream="event",
            event_ts_utc=f"{report_date}T15:10:00Z",
            session_id=session_id,
            level="WARNING",
            source="risk.layer",
            event_type="POSITION_SIZE_CLIPPED",
            message="Requested size was clipped back to the fixed-risk limit.",
            context={"symbol": "MNQ", "trade_id": "TRADE-P-002", "risk_amount": 250.0},
        ),
    )

    append_jsonl(
        event_path,
        build_base_log_entry(
            stream="event",
            event_ts_utc=f"{report_date}T15:11:00Z",
            session_id=session_id,
            level="WARNING",
            source="risk.layer",
            event_type="RISK_VETO",
            message="A late-session breakout attempt was blocked by the risk layer.",
            context={"symbol": "MNQ", "reason": "unstable_conditions"},
        ),
    )

    append_jsonl(
        event_path,
        build_base_log_entry(
            stream="event",
            event_ts_utc=f"{report_date}T15:20:00Z",
            session_id=session_id,
            level="WARNING",
            source="risk.layer",
            event_type="STOP_INVALIDATION_RULE_BLOCK",
            message="One setup was blocked because the stop / invalidation relationship was not acceptable.",
            context={"symbol": "MNQ"},
        ),
    )

    # --------------------------------------------------------------------------
    # TRADE LOGS
    # --------------------------------------------------------------------------
    trade_rows = [
        # Closed losing trade
        build_base_log_entry(
            "trade", f"{report_date}T14:02:05Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_SUBMITTED", "MES long order submitted.",
            {
                "trade_state": "SUBMITTED",
                "symbol": "MES",
                "side": "BUY",
                "qty": 1,
                "order_id": "PSIM-P-001-A",
                "trade_id": "TRADE-P-001",
                "fill_price": None,
                "realized_pnl_delta": 0.0,
                "fee_delta": 0.0,
                "trade_closed": False,
            }
        ),
        build_base_log_entry(
            "trade", f"{report_date}T14:02:08Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_ACKNOWLEDGED", "MES long order acknowledged.",
            {
                "trade_state": "ACKNOWLEDGED",
                "symbol": "MES",
                "side": "BUY",
                "qty": 1,
                "order_id": "PSIM-P-001-A",
                "trade_id": "TRADE-P-001",
                "fill_price": None,
                "realized_pnl_delta": 0.0,
                "fee_delta": 0.0,
                "trade_closed": False,
            }
        ),
        build_base_log_entry(
            "trade", f"{report_date}T14:02:10Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_FILLED", "MES entry order filled.",
            {
                "trade_state": "FILLED",
                "symbol": "MES",
                "side": "BUY",
                "qty": 1,
                "order_id": "PSIM-P-001-A",
                "trade_id": "TRADE-P-001",
                "fill_price": 5278.50,
                "realized_pnl_delta": 0.0,
                "fee_delta": 2.40,
                "trade_closed": False,
                "position_status_after_event": "OPEN",
            }
        ),
        build_base_log_entry(
            "trade", f"{report_date}T14:25:10Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_FILLED", "MES exit order filled and trade closed at a loss.",
            {
                "trade_state": "FILLED",
                "symbol": "MES",
                "side": "SELL",
                "qty": 1,
                "order_id": "PSIM-P-001-B",
                "trade_id": "TRADE-P-001",
                "fill_price": 5275.90,
                "realized_pnl_delta": -130.0,
                "fee_delta": 2.40,
                "trade_closed": True,
                "position_status_after_event": "CLOSED",
            }
        ),
        # Unresolved order for a second trade
        build_base_log_entry(
            "trade", f"{report_date}T15:12:05Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_SUBMITTED", "MNQ short order submitted.",
            {
                "trade_state": "SUBMITTED",
                "symbol": "MNQ",
                "side": "SELL",
                "qty": 1,
                "order_id": "PSIM-P-002-A",
                "trade_id": "TRADE-P-002",
                "fill_price": None,
                "realized_pnl_delta": 0.0,
                "fee_delta": 0.0,
                "trade_closed": False,
            }
        ),
        build_base_log_entry(
            "trade", f"{report_date}T15:12:06Z", session_id, "INFO", "execution.paper_sim",
            "ORDER_ACKNOWLEDGED", "MNQ short order acknowledged.",
            {
                "trade_state": "ACKNOWLEDGED",
                "symbol": "MNQ",
                "side": "SELL",
                "qty": 1,
                "order_id": "PSIM-P-002-A",
                "trade_id": "TRADE-P-002",
                "fill_price": None,
                "realized_pnl_delta": 0.0,
                "fee_delta": 0.0,
                "trade_closed": False,
            }
        ),
    ]

    for row in trade_rows:
        append_jsonl(trade_path, row)

    # --------------------------------------------------------------------------
    # ERROR LOGS
    # --------------------------------------------------------------------------
    append_jsonl(
        error_path,
        build_base_log_entry(
            stream="error",
            event_ts_utc=f"{report_date}T15:47:50Z",
            session_id=session_id,
            level="ERROR",
            source="data.feed_monitor",
            event_type="PRICE_FEED_TIMEOUT",
            message="Market data heartbeat was missed beyond the allowed threshold.",
            context={"exception_type": "TimeoutError", "recoverable": True},
        ),
    )

    append_jsonl(
        error_path,
        build_base_log_entry(
            stream="error",
            event_ts_utc=f"{report_date}T15:48:20Z",
            session_id=session_id,
            level="CRITICAL",
            source="execution.adapter",
            event_type="BROKER_ADAPTER_ERROR",
            message="Execution adapter state became unreliable during the session.",
            context={"exception_type": "AdapterSyncError", "recoverable": False},
        ),
    )

    runtime_state = {
        "state_version": "module9_lesson4_v1",
        "bot_name": "RENKO_BOT_BUILD",
        "deployment_mode": "LOCAL_FIRST",
        "trading_mode": "PAPER_SIM_REFERENCE_PATH",
        "current_session_id": session_id,
        "previous_session_id": None,
        "session_status": "RUNNING",
        "execution_state": "UNKNOWN",
        "last_start_utc": f"{report_date}T13:30:00Z",
        "last_stop_utc": None,
        "last_shutdown_status": "DIRTY",
        "recovery_required": True,
        "recovery_reason": "Dirty session end with unresolved operational state.",
        "last_processed_event_id": 2050,
        "next_expected_event_id": 2051,
        "last_submitted_order_event_id": 2048,
        "open_position_count": 1,
        "open_order_count": 1,
        "last_checkpoint_id": "problem-checkpoint-001",
        "last_checkpoint_utc": f"{report_date}T15:48:10Z",
    }

    position_state = {
        "as_of_utc": f"{report_date}T15:48:10Z",
        "net_exposure_state": "OPEN_EXPOSURE",
        "positions": [
            {
                "trade_id": "TRADE-P-003",
                "symbol": "MNQ",
                "side": "SELL",
                "qty": 1,
                "avg_entry_price": 18342.50,
                "stop_price": 18360.00,
                "invalidation_price": 18361.00,
                "position_status": "OPEN",
            }
        ],
        "pending_orders": [
            {
                "order_id": "PSIM-P-002-A",
                "symbol": "MNQ",
                "side": "SELL",
                "qty": 1,
                "requested_price": 18339.75,
                "order_status": "ACKNOWLEDGED",
                "submitted_event_id": 2048,
            }
        ],
    }

    write_json(state_root / "runtime_state.json", runtime_state)
    write_json(state_root / "position_state.json", position_state)

    return logs_root, state_root, reports_root


# ======================================================================================
# SECTION 7 - DAILY REPORT BUILDER
# ======================================================================================
# This is the core lesson build.
# It reads persisted evidence and turns it into a report packet.
# ======================================================================================

class DailyReportBuilder:
    """
    Build a daily operations report from persisted logs and state.

    WHY THIS CLASS EXISTS
    ---------------------
    The bot should not finish the day with only raw evidence.
    It should summarise the day into a reviewable packet.

    INPUTS
    ------
    namespace   : logical report namespace
    report_date : the date being reviewed (YYYY-MM-DD)
    logs_root   : root folder containing stream folders
    state_root  : root folder containing runtime_state.json and position_state.json
    output_root : report destination folder

    OUTPUTS
    -------
    - one JSON daily report
    - one text daily report

    WHAT PROBLEM THIS PREVENTS
    --------------------------
    This prevents the operator from having to manually reconstruct the day from:
    - scattered log files
    - partial memory
    - vague impressions
    """

    def __init__(self, namespace: str, report_date: str, logs_root: Path, state_root: Path, output_root: Path) -> None:
        self.namespace = namespace
        self.report_date = report_date
        self.logs_root = logs_root
        self.state_root = state_root
        self.output_root = output_root

        ensure_dir(self.output_root)

        self.system_log_path = self.logs_root / "system" / f"system_{self.report_date}.jsonl"
        self.event_log_path = self.logs_root / "event" / f"event_{self.report_date}.jsonl"
        self.trade_log_path = self.logs_root / "trade" / f"trade_{self.report_date}.jsonl"
        self.error_log_path = self.logs_root / "error" / f"error_{self.report_date}.jsonl"

        self.runtime_state_path = self.state_root / "runtime_state.json"
        self.position_state_path = self.state_root / "position_state.json"

        self.report_json_path = self.output_root / f"daily_report_{self.report_date}.json"
        self.report_text_path = self.output_root / f"daily_report_{self.report_date}.txt"

    # ----------------------------------------------------------------------------------
    # LOADERS
    # ----------------------------------------------------------------------------------

    def load_all_sources(self) -> Dict[str, Any]:
        """
        Load all persisted evidence needed for report construction.

        WHY THIS EXISTS
        ---------------
        Daily reporting should use persisted truth, not transient runtime memory.
        """
        return {
            "system_rows": read_jsonl(self.system_log_path),
            "event_rows": read_jsonl(self.event_log_path),
            "trade_rows": read_jsonl(self.trade_log_path),
            "error_rows": read_jsonl(self.error_log_path),
            "runtime_state": read_json(self.runtime_state_path),
            "position_state": read_json(self.position_state_path),
        }

    # ----------------------------------------------------------------------------------
    # CALCULATION HELPERS
    # ----------------------------------------------------------------------------------

    def _round2(self, value: float) -> float:
        """Round to two decimals for cleaner report output."""
        return round(float(value), 2)

    def _build_trade_rollup(self, trade_rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        """
        Aggregate trade log rows by trade_id.

        WHY THIS EXISTS
        ---------------
        Daily P&L should be calculated at the trade level, not merely at the row level.

        EXAMPLE
        -------
        One trade may have:
        - submit row
        - acknowledge row
        - entry fill row
        - exit fill row

        The report should roll that into one closed trade outcome.

        OUTPUT
        ------
        A dictionary keyed by trade_id with per-trade aggregated metrics.
        """
        trade_rollup: Dict[str, Dict[str, Any]] = {}

        for row in trade_rows:
            context = row.get("context", {})
            trade_id = context.get("trade_id")
            if not trade_id:
                continue

            symbol = context.get("symbol")
            trade_rollup.setdefault(
                trade_id,
                {
                    "trade_id": trade_id,
                    "symbol": symbol,
                    "gross_realized_pnl": 0.0,
                    "fees": 0.0,
                    "closed": False,
                    "saw_rows": 0,
                },
            )

            trade_rollup[trade_id]["saw_rows"] += 1
            trade_rollup[trade_id]["gross_realized_pnl"] += float(context.get("realized_pnl_delta", 0.0) or 0.0)
            trade_rollup[trade_id]["fees"] += float(context.get("fee_delta", 0.0) or 0.0)

            # A trade is considered closed if any row marks it closed.
            if bool(context.get("trade_closed", False)):
                trade_rollup[trade_id]["closed"] = True

            # Track symbol even if the first row did not have it for some reason.
            if not trade_rollup[trade_id]["symbol"] and symbol:
                trade_rollup[trade_id]["symbol"] = symbol

        return trade_rollup

    def build_pnl_summary(self, trade_rows: List[Dict[str, Any]]) -> PnLSummary:
        """
        Build the daily P&L summary from trade rows.

        IMPORTANT
        ---------
        The report focuses on CLOSED trades only for daily realized P&L.

        WHY THIS EXISTS
        ---------------
        This prevents the report from pretending open exposure is realized profit or loss.
        """
        rollup = self._build_trade_rollup(trade_rows)

        closed_trade_nets: List[float] = []
        gross_realized_total = 0.0
        total_fees = 0.0

        for trade in rollup.values():
            if not trade["closed"]:
                continue

            gross = float(trade["gross_realized_pnl"])
            fees = float(trade["fees"])
            net = gross - fees

            gross_realized_total += gross
            total_fees += fees
            closed_trade_nets.append(net)

        winning = [x for x in closed_trade_nets if x > 0]
        losing = [x for x in closed_trade_nets if x < 0]
        breakeven = [x for x in closed_trade_nets if x == 0]

        win_rate_pct = (len(winning) / len(closed_trade_nets) * 100.0) if closed_trade_nets else 0.0
        avg_win = sum(winning) / len(winning) if winning else 0.0
        avg_loss = sum(losing) / len(losing) if losing else 0.0
        largest_win = max(winning) if winning else 0.0
        largest_loss = min(losing) if losing else 0.0

        gross_profit = sum(winning)
        gross_loss_abs = abs(sum(losing))
        profit_factor = (gross_profit / gross_loss_abs) if gross_loss_abs > 0 else None

        return PnLSummary(
            gross_realized_pnl=self._round2(gross_realized_total),
            total_fees=self._round2(total_fees),
            net_realized_pnl=self._round2(gross_realized_total - total_fees),
            closed_trade_count=len(closed_trade_nets),
            winning_trade_count=len(winning),
            losing_trade_count=len(losing),
            breakeven_trade_count=len(breakeven),
            win_rate_pct=self._round2(win_rate_pct),
            avg_win=self._round2(avg_win),
            avg_loss=self._round2(avg_loss),
            largest_win=self._round2(largest_win),
            largest_loss=self._round2(largest_loss),
            profit_factor=self._round2(profit_factor) if profit_factor is not None else None,
        )

    def build_trade_summary(self, trade_rows: List[Dict[str, Any]]) -> TradeSummary:
        """
        Build the trade activity summary.

        WHY THIS EXISTS
        ---------------
        The operator needs to know what the bot actually did today:
        - how many orders were submitted
        - how many were acknowledged
        - how many filled
        - how many closed
        - which symbols were involved
        """
        submitted_orders = 0
        acknowledged_orders = 0
        filled_events = 0
        rejected_orders = 0
        cancelled_orders = 0
        reconciled_events = 0

        symbols: set[str] = set()

        for row in trade_rows:
            event_type = row.get("event_type", "")
            context = row.get("context", {})
            trade_state = context.get("trade_state", "")
            symbol = context.get("symbol")

            if symbol:
                symbols.add(symbol)

            if event_type == "ORDER_SUBMITTED" or trade_state == "SUBMITTED":
                submitted_orders += 1
            if event_type == "ORDER_ACKNOWLEDGED" or trade_state == "ACKNOWLEDGED":
                acknowledged_orders += 1
            if event_type == "ORDER_FILLED" or trade_state == "FILLED":
                filled_events += 1
            if event_type == "ORDER_REJECTED" or trade_state == "REJECTED":
                rejected_orders += 1
            if event_type == "ORDER_CANCELLED" or trade_state == "CANCELLED":
                cancelled_orders += 1
            if event_type == "ORDER_RECONCILED" or trade_state == "RECONCILED":
                reconciled_events += 1

        rollup = self._build_trade_rollup(trade_rows)
        closed_trade_ids = sorted([trade_id for trade_id, item in rollup.items() if item["closed"]])
        open_trade_ids = sorted([trade_id for trade_id, item in rollup.items() if not item["closed"]])

        return TradeSummary(
            submitted_orders=submitted_orders,
            acknowledged_orders=acknowledged_orders,
            filled_events=filled_events,
            rejected_orders=rejected_orders,
            cancelled_orders=cancelled_orders,
            reconciled_events=reconciled_events,
            symbols_traded=sorted(symbols),
            closed_trade_ids=closed_trade_ids,
            open_trade_ids=open_trade_ids,
        )

    def build_risk_summary(self, event_rows: List[Dict[str, Any]]) -> RiskSummary:
        """
        Build the risk summary from event rows.

        WHY THIS EXISTS
        ---------------
        Trade count alone does not show whether the risk layer was active.
        This section shows:
        - what got approved
        - what got vetoed
        - what got clipped
        - what declared risk sizes were being used
        """
        signals_approved = 0
        risk_vetoes = 0
        size_clipped = 0
        invalidation_rule_blocks = 0
        declared_risk_amounts: List[float] = []

        for row in event_rows:
            event_type = row.get("event_type", "")
            context = row.get("context", {})

            if event_type == "SIGNAL_APPROVED_FOR_EXECUTION":
                signals_approved += 1
            if "RISK_VETO" in event_type or "RISK_BLOCK" in event_type:
                risk_vetoes += 1
            if "SIZE_CLIPPED" in event_type:
                size_clipped += 1
            if "INVALIDATION" in event_type or "STOP_INVALIDATION" in event_type:
                invalidation_rule_blocks += 1

            risk_amount = context.get("risk_amount")
            if risk_amount is not None:
                declared_risk_amounts.append(float(risk_amount))

        avg_risk = sum(declared_risk_amounts) / len(declared_risk_amounts) if declared_risk_amounts else 0.0
        max_risk = max(declared_risk_amounts) if declared_risk_amounts else 0.0

        return RiskSummary(
            signals_approved_count=signals_approved,
            risk_veto_count=risk_vetoes,
            size_clipped_count=size_clipped,
            invalidation_rule_block_count=invalidation_rule_blocks,
            avg_declared_risk_amount=self._round2(avg_risk),
            max_declared_risk_amount=self._round2(max_risk),
        )

    def build_error_summary(self, error_rows: List[Dict[str, Any]]) -> ErrorSummary:
        """
        Build the error summary.

        WHY THIS EXISTS
        ---------------
        The operator needs to distinguish:
        - routine recoverable problems
        - serious critical failures
        - fatal conditions that make the day less trustworthy
        """
        error_count = len(error_rows)
        critical_error_count = 0
        recoverable_error_count = 0
        fatal_error_count = 0
        error_types: set[str] = set()

        for row in error_rows:
            level = row.get("level", "")
            event_type = row.get("event_type", "")
            context = row.get("context", {})
            recoverable = bool(context.get("recoverable", False))

            if level == "CRITICAL":
                critical_error_count += 1
            if recoverable:
                recoverable_error_count += 1
            else:
                fatal_error_count += 1

            if event_type:
                error_types.add(event_type)

        return ErrorSummary(
            error_count=error_count,
            critical_error_count=critical_error_count,
            recoverable_error_count=recoverable_error_count,
            fatal_error_count=fatal_error_count,
            distinct_error_types=sorted(error_types),
        )

    def build_end_of_day_state(self, runtime_state: Dict[str, Any], position_state: Dict[str, Any]) -> EndOfDayState:
        """
        Build the end-of-day state view.

        WHY THIS EXISTS
        ---------------
        The report should not stop at trade and error metrics.
        It must also say how the bot ended the session:
        - flat or exposed
        - clean or dirty
        - stopped or still marked running
        """
        return EndOfDayState(
            session_status=runtime_state.get("session_status", "UNKNOWN"),
            execution_state=runtime_state.get("execution_state", "UNKNOWN"),
            last_shutdown_status=runtime_state.get("last_shutdown_status", "UNKNOWN"),
            last_processed_event_id=int(runtime_state.get("last_processed_event_id", 0)),
            next_expected_event_id=int(runtime_state.get("next_expected_event_id", 0)),
            net_exposure_state=position_state.get("net_exposure_state", "UNKNOWN"),
            open_position_count=int(runtime_state.get("open_position_count", 0)),
            open_order_count=int(runtime_state.get("open_order_count", 0)),
        )

    def build_operations_summary(
        self,
        system_rows: List[Dict[str, Any]],
        runtime_state: Dict[str, Any],
        pnl_summary: PnLSummary,
        error_summary: ErrorSummary,
        end_of_day_state: EndOfDayState,
    ) -> OperationsSummary:
        """
        Build the operations summary and trust status.

        TRUST STATUS RULES
        ------------------
        TRUSTED
            No serious operational issues detected.

        CAUTION
            Day is understandable, but some friction or unresolved caution flags exist.

        MANUAL_REVIEW
            Dirty shutdown, critical errors, unresolved order state, or similar strong problems.

        WHY THIS EXISTS
        ---------------
        The operator needs an operational headline, not just raw component counts.
        """
        startup_count = 0
        shutdown_count = 0
        execution_pause_count = 0

        for row in system_rows:
            event_type = row.get("event_type", "")
            if event_type == "BOT_STARTUP":
                startup_count += 1
            if event_type == "BOT_SHUTDOWN":
                shutdown_count += 1
            if event_type == "EXECUTION_PAUSED":
                execution_pause_count += 1

        dirty_shutdown_detected = runtime_state.get("last_shutdown_status") == "DIRTY"
        recovery_required = bool(runtime_state.get("recovery_required", False))

        if (
            dirty_shutdown_detected
            or end_of_day_state.open_order_count > 0
            or error_summary.critical_error_count > 0
            or recovery_required
        ):
            report_trust_status = "MANUAL_REVIEW"
        elif (
            error_summary.error_count > 0
            or execution_pause_count > 0
            or end_of_day_state.open_position_count > 0
            or pnl_summary.net_realized_pnl < 0
        ):
            report_trust_status = "CAUTION"
        else:
            report_trust_status = "TRUSTED"

        return OperationsSummary(
            startup_count=startup_count,
            shutdown_count=shutdown_count,
            execution_pause_count=execution_pause_count,
            dirty_shutdown_detected=dirty_shutdown_detected,
            recovery_required=recovery_required,
            report_trust_status=report_trust_status,
        )

    def build_manual_review_flags(
        self,
        pnl_summary: PnLSummary,
        risk_summary: RiskSummary,
        error_summary: ErrorSummary,
        operations_summary: OperationsSummary,
        end_of_day_state: EndOfDayState,
    ) -> List[str]:
        """
        Build the manual review flags list.

        WHY THIS EXISTS
        ---------------
        The operator should not have to infer the reasons for concern.
        The report should surface them explicitly.

        EXAMPLES
        --------
        - dirty shutdown detected
        - unresolved orders remain
        - critical errors occurred
        """
        flags: List[str] = []

        if operations_summary.dirty_shutdown_detected:
            flags.append("Dirty shutdown detected.")

        if end_of_day_state.open_order_count > 0:
            flags.append("Unresolved pending order state remains at end of day.")

        if end_of_day_state.open_position_count > 0:
            flags.append("Open exposure remains at end of day.")

        if error_summary.critical_error_count > 0:
            flags.append("One or more critical operational errors occurred.")

        if error_summary.error_count > 0 and error_summary.recoverable_error_count > 0:
            flags.append("Recoverable errors occurred and should be reviewed.")

        if operations_summary.execution_pause_count > 0:
            flags.append("Execution was paused during the session.")

        if risk_summary.risk_veto_count > 0:
            flags.append("The risk layer vetoed at least one setup today.")

        if risk_summary.size_clipped_count > 0:
            flags.append("Position size clipping occurred today.")

        if pnl_summary.net_realized_pnl < 0:
            flags.append("Net realized P&L finished negative.")

        if not flags:
            flags.append("No material manual-review flags raised for this day.")

        return flags

    # ----------------------------------------------------------------------------------
    # EXPORTS
    # ----------------------------------------------------------------------------------

    def build_report_payload(self) -> DailyReport:
        """
        Build the full report payload from persisted evidence.

        WHY THIS EXISTS
        ---------------
        This is the main orchestration method for the reporting layer.
        """
        sources = self.load_all_sources()

        pnl_summary = self.build_pnl_summary(sources["trade_rows"])
        trade_summary = self.build_trade_summary(sources["trade_rows"])
        risk_summary = self.build_risk_summary(sources["event_rows"])
        error_summary = self.build_error_summary(sources["error_rows"])
        end_of_day_state = self.build_end_of_day_state(sources["runtime_state"], sources["position_state"])
        operations_summary = self.build_operations_summary(
            system_rows=sources["system_rows"],
            runtime_state=sources["runtime_state"],
            pnl_summary=pnl_summary,
            error_summary=error_summary,
            end_of_day_state=end_of_day_state,
        )
        review_flags = self.build_manual_review_flags(
            pnl_summary=pnl_summary,
            risk_summary=risk_summary,
            error_summary=error_summary,
            operations_summary=operations_summary,
            end_of_day_state=end_of_day_state,
        )

        return DailyReport(
            generated_at_utc=utc_now_iso(),
            namespace=self.namespace,
            report_date=self.report_date,
            pnl_summary=asdict(pnl_summary),
            trade_summary=asdict(trade_summary),
            risk_summary=asdict(risk_summary),
            error_summary=asdict(error_summary),
            operations_summary=asdict(operations_summary),
            end_of_day_state=asdict(end_of_day_state),
            manual_review_flags=review_flags,
            source_files={
                "system_log_path": str(self.system_log_path),
                "event_log_path": str(self.event_log_path),
                "trade_log_path": str(self.trade_log_path),
                "error_log_path": str(self.error_log_path),
                "runtime_state_path": str(self.runtime_state_path),
                "position_state_path": str(self.position_state_path),
            },
        )

    def build_text_report(self, report: DailyReport) -> str:
        """
        Build a human-readable daily report text file.

        WHY THIS EXISTS
        ---------------
        Machine-readable JSON is important for downstream tooling.
        Human-readable text is important for fast operator review.

        WHAT THIS PREVENTS
        ------------------
        This prevents the operator from having to inspect raw JSON if they only
        want the daily summary.
        """
        lines: List[str] = []

        lines.append("=" * 100)
        lines.append(f"RENKO BOT BUILD - DAILY REPORT")
        lines.append("=" * 100)
        lines.append(f"Generated at UTC       : {report.generated_at_utc}")
        lines.append(f"Namespace              : {report.namespace}")
        lines.append(f"Report date            : {report.report_date}")
        lines.append("")

        lines.append("P&L SUMMARY")
        lines.append("-" * 11)
        for key, value in report.pnl_summary.items():
            lines.append(f"{key:25s}: {value}")
        lines.append("")

        lines.append("TRADE SUMMARY")
        lines.append("-" * 13)
        for key, value in report.trade_summary.items():
            lines.append(f"{key:25s}: {value}")
        lines.append("")

        lines.append("RISK SUMMARY")
        lines.append("-" * 12)
        for key, value in report.risk_summary.items():
            lines.append(f"{key:25s}: {value}")
        lines.append("")

        lines.append("ERROR SUMMARY")
        lines.append("-" * 13)
        for key, value in report.error_summary.items():
            lines.append(f"{key:25s}: {value}")
        lines.append("")

        lines.append("OPERATIONS SUMMARY")
        lines.append("-" * 18)
        for key, value in report.operations_summary.items():
            lines.append(f"{key:25s}: {value}")
        lines.append("")

        lines.append("END OF DAY STATE")
        lines.append("-" * 16)
        for key, value in report.end_of_day_state.items():
            lines.append(f"{key:25s}: {value}")
        lines.append("")

        lines.append("MANUAL REVIEW FLAGS")
        lines.append("-" * 19)
        for flag in report.manual_review_flags:
            lines.append(f"- {flag}")
        lines.append("")

        lines.append("SOURCE FILES")
        lines.append("-" * 12)
        for key, value in report.source_files.items():
            lines.append(f"{key:25s}: {value}")

        return "\n".join(lines)

    def export_report(self) -> DailyReport:
        """
        Build and export both report formats.

        OUTPUTS
        -------
        - JSON report
        - text report

        WHY THIS EXISTS
        ---------------
        The lesson standard is:
        - machine-readable output for tooling
        - human-readable output for operators
        """
        report = self.build_report_payload()
        write_json(self.report_json_path, asdict(report))
        self.report_text_path.write_text(self.build_text_report(report), encoding="utf-8")
        return report

    def print_terminal_summary(self, report: DailyReport) -> None:
        """
        Print a concise terminal summary.

        WHY THIS EXISTS
        ---------------
        The terminal summary is the fast read.
        The exported files are the full read.
        """
        divider = "=" * 100
        print(divider)
        print(f"MODULE 9 LESSON 4 - DAILY REPORT SUMMARY")
        print(divider)
        print(f"Namespace                  : {report.namespace}")
        print(f"Report date                : {report.report_date}")
        print(f"Net realized P&L           : {report.pnl_summary['net_realized_pnl']}")
        print(f"Closed trade count         : {report.pnl_summary['closed_trade_count']}")
        print(f"Win rate %                 : {report.pnl_summary['win_rate_pct']}")
        print(f"Risk veto count            : {report.risk_summary['risk_veto_count']}")
        print(f"Error count                : {report.error_summary['error_count']}")
        print(f"Critical error count       : {report.error_summary['critical_error_count']}")
        print(f"Trust status               : {report.operations_summary['report_trust_status']}")
        print(f"Open position count        : {report.end_of_day_state['open_position_count']}")
        print(f"Open order count           : {report.end_of_day_state['open_order_count']}")
        print()
        print("Manual review flags")
        print("-------------------")
        for flag in report.manual_review_flags:
            print(f"- {flag}")
        print()
        print("Exported files")
        print("--------------")
        print(f"JSON report                : {self.report_json_path}")
        print(f"Text report                : {self.report_text_path}")
        print(divider)


# ======================================================================================
# SECTION 8 - DEMO SCENARIO RUNNERS
# ======================================================================================
# One command runs both daily reporting scenarios.
# This makes the lesson easy to inspect and explain on camera.
# ======================================================================================

def run_green_day_demo() -> None:
    """
    Run the clean / green day demo.

    WHAT THIS DEMONSTRATES
    ----------------------
    A day can be:
    - profitable
    - cleanly shut down
    - flat at end of day
    - reportable without major manual review issues
    """
    namespace = "lesson4_green_day_demo"
    report_date = "2026-03-25"

    logs_root, state_root, reports_root = create_demo_namespace_green(namespace, report_date)
    builder = DailyReportBuilder(namespace, report_date, logs_root, state_root, reports_root)
    report = builder.export_report()
    builder.print_terminal_summary(report)


def run_problem_day_demo() -> None:
    """
    Run the messy operational day demo.

    WHAT THIS DEMONSTRATES
    ----------------------
    A day can end with:
    - negative net result
    - pauses
    - errors
    - dirty shutdown
    - unresolved state
    - mandatory manual review
    """
    namespace = "lesson4_problem_day_demo"
    report_date = "2026-03-25"

    logs_root, state_root, reports_root = create_demo_namespace_problem(namespace, report_date)
    builder = DailyReportBuilder(namespace, report_date, logs_root, state_root, reports_root)
    report = builder.export_report()
    builder.print_terminal_summary(report)


# ======================================================================================
# SECTION 9 - MAIN FLOW
# ======================================================================================
# This lesson is designed to run in one command and produce two contrasting reports.
# ======================================================================================

def main() -> None:
    """
    Run both daily reporting demo scenarios.

    WHAT THE STUDENT SHOULD DO AFTER RUNNING
    ----------------------------------------
    Compare the green day report and the problem day report.

    Specifically inspect:
    - net realized P&L
    - trust status
    - manual review flags
    - end-of-day state
    - the exported text report

    That comparison is the core teaching point of the lesson.
    """
    run_green_day_demo()
    print()
    run_problem_day_demo()


if __name__ == "__main__":
    main()