# execution_engine_lesson5.py

"""
MODULE 7 - LESSON 5
Add Safety and Circuit Breakers

WHAT THIS FILE DOES
-------------------
This file extends a PaperSim-style execution layer with execution-level safety controls.

It shows how the execution layer can refuse to act when the machine is not in a safe
operating condition, even if strategy and risk have already approved a trade.

WHY THIS EXISTS
---------------
A serious bot needs more than order submission and lifecycle state.
It also needs a "do not act" layer inside execution.

This file adds the four reference controls for this lesson:

1) Disconnect logic
2) Feed failure / stale feed response
3) Daily loss kill switch
4) Explicit execution pause states

HOW THIS FITS THE ARCHITECTURE
------------------------------
Strategy proposes
-> Risk approves or rejects
-> Execution checks operating safety
-> Execution acts only if the environment is safe

INPUTS THIS FILE EXPECTS
------------------------
The main input is an ApprovedDecision object:
- symbol
- side
- quantity
- intended price
- optional stop
- reason text / audit notes

OUTPUTS THIS FILE CREATES
-------------------------
- ExecutionResponse objects
- PaperOrder objects
- execution events
- safety snapshots
- position state updates

WHAT PROBLEM THIS PREVENTS
--------------------------
This file prevents the bot from acting blindly when:
- the engine is disconnected
- the market feed is stale
- the operator has paused execution
- daily realised losses have hit the kill limit
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Dict, List, Optional
import uuid


# =============================================================================
# ENUMS
# =============================================================================
# These enums make the execution layer explicit and auditable.
# Stringly-typed status fields create debugging chaos later.
# Explicit enums make logs, dashboards, and state transitions much cleaner.
# =============================================================================

class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    RECONCILED = "RECONCILED"


class ExecutionSafetyMode(str, Enum):
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    KILLED = "KILLED"


class PauseReason(str, Enum):
    NONE = "NONE"
    MANUAL_PAUSE = "MANUAL_PAUSE"
    DISCONNECTED = "DISCONNECTED"
    FEED_STALE = "FEED_STALE"
    DAILY_LOSS_LIMIT = "DAILY_LOSS_LIMIT"


# =============================================================================
# DATA MODELS
# =============================================================================
# These structures keep execution inputs and outputs organised.
# The goal is not cleverness. The goal is clarity.
# =============================================================================

@dataclass
class ApprovedDecision:
    """
    This object represents a decision that has ALREADY passed the strategy and risk layers.

    Important:
    Execution does not decide whether the trade idea is good.
    Execution only decides whether it is safe to ACT right now.
    """
    decision_id: str
    symbol: str
    side: Side
    quantity: int
    intended_price: float
    stop_price: Optional[float]
    rationale: str


@dataclass
class PaperOrder:
    """
    This is the execution-layer order object.

    In a live system this might map to a broker order.
    Here it remains a PaperSim order so the student can study the flow safely.
    """
    order_id: str
    decision_id: str
    symbol: str
    side: Side
    quantity: int
    intended_price: float
    created_at: datetime
    status: OrderStatus = OrderStatus.SUBMITTED
    filled_quantity: int = 0
    average_fill_price: Optional[float] = None


@dataclass
class PositionState:
    """
    This tracks a simple per-symbol position.

    For this lesson we keep the position model deliberately clean.
    The point is safety logic, not advanced portfolio accounting.
    """
    symbol: str
    quantity: int = 0
    average_entry_price: float = 0.0
    realized_pnl: float = 0.0


@dataclass
class ExecutionEvent:
    """
    Every important action or safety refusal should emit an event.

    Why?
    Because dashboards, logs, audits, and debugging all depend on event visibility.
    """
    timestamp: datetime
    event_type: str
    message: str
    symbol: Optional[str] = None
    order_id: Optional[str] = None
    decision_id: Optional[str] = None
    details: Dict[str, object] = field(default_factory=dict)


@dataclass
class SafetyConfig:
    """
    The execution safety config defines operational boundaries.

    max_daily_loss:
        The maximum allowed realised loss for the trading day before the kill switch wins.

    max_feed_staleness_seconds:
        The maximum age of the most recent feed heartbeat before execution treats the feed
        as stale and pauses order submission.
    """
    max_daily_loss: float = 500.0
    max_feed_staleness_seconds: int = 30


@dataclass
class SafetySnapshot:
    """
    This is the plain-English / machine-readable view of the engine's current safety state.
    """
    timestamp: datetime
    safety_mode: ExecutionSafetyMode
    pause_reason: PauseReason
    connected: bool
    feed_age_seconds: Optional[float]
    feed_is_stale: bool
    manual_pause: bool
    daily_realized_pnl: float
    max_daily_loss: float


@dataclass
class ExecutionResponse:
    """
    This is returned to the caller after the execution layer inspects safety and either:
    - accepts the decision and creates an order
    - blocks the decision for an explicit reason

    The response is intentionally verbose because operational clarity matters.
    """
    accepted: bool
    execution_state: str
    message: str
    order_id: Optional[str]
    block_reason: Optional[str]
    safety_snapshot: SafetySnapshot


# =============================================================================
# EXECUTION ENGINE
# =============================================================================
# This is the lesson's main object.
# It sits behind the execution contract and adds safety controls to PaperSim.
# =============================================================================

class PaperExecutionEngine:
    def __init__(self, safety_config: SafetyConfig) -> None:
        self.safety_config = safety_config

        # Connection and feed tracking
        self.connected: bool = True
        self.feed_last_heartbeat: Optional[datetime] = None

        # Operator-driven pause control
        self.manual_pause: bool = False

        # Daily realised P&L tracking for the kill switch
        self.current_trading_day = datetime.now(timezone.utc).date()
        self.daily_realized_pnl: float = 0.0

        # Core state stores
        self.orders: Dict[str, PaperOrder] = {}
        self.positions: Dict[str, PositionState] = {}
        self.events: List[ExecutionEvent] = []

    # -------------------------------------------------------------------------
    # UTILITY: DAILY RESET
    # -------------------------------------------------------------------------
    # This prevents yesterday's kill switch from incorrectly contaminating today.
    # In a real system, the session boundary would be aligned to the market/trading day.
    # -------------------------------------------------------------------------
    def _roll_day_if_needed(self, now: datetime) -> None:
        if now.date() != self.current_trading_day:
            old_day = self.current_trading_day
            self.current_trading_day = now.date()
            self.daily_realized_pnl = 0.0

            self._log_event(
                event_type="DAILY_RESET",
                message="Trading day rolled forward. Daily realised P&L reset.",
                details={"old_day": str(old_day), "new_day": str(self.current_trading_day)}
            )

    # -------------------------------------------------------------------------
    # UTILITY: EVENT LOGGING
    # -------------------------------------------------------------------------
    # Every important action goes through this so the event trail stays consistent.
    # -------------------------------------------------------------------------
    def _log_event(
        self,
        event_type: str,
        message: str,
        symbol: Optional[str] = None,
        order_id: Optional[str] = None,
        decision_id: Optional[str] = None,
        details: Optional[Dict[str, object]] = None
    ) -> None:
        event = ExecutionEvent(
            timestamp=datetime.now(timezone.utc),
            event_type=event_type,
            message=message,
            symbol=symbol,
            order_id=order_id,
            decision_id=decision_id,
            details=details or {}
        )
        self.events.append(event)

    # -------------------------------------------------------------------------
    # SAFETY CONTROL: CONNECTION STATUS
    # -------------------------------------------------------------------------
    # Disconnect logic belongs here because execution must know whether it is
    # in a fit state to act.
    # -------------------------------------------------------------------------
    def set_connection_status(self, is_connected: bool) -> None:
        self.connected = is_connected

        if is_connected:
            self._log_event(
                event_type="CONNECTION_RESTORED",
                message="Execution connection restored."
            )
        else:
            self._log_event(
                event_type="CONNECTION_LOST",
                message="Execution connection lost. New submissions must be blocked."
            )

    # -------------------------------------------------------------------------
    # SAFETY CONTROL: FEED HEARTBEAT
    # -------------------------------------------------------------------------
    # A stale feed is dangerous because the bot may look alive while acting on
    # old information. We track heartbeat freshness here.
    # -------------------------------------------------------------------------
    def register_feed_heartbeat(self, heartbeat_time: Optional[datetime] = None) -> None:
        heartbeat_time = heartbeat_time or datetime.now(timezone.utc)
        self.feed_last_heartbeat = heartbeat_time

        self._log_event(
            event_type="FEED_HEARTBEAT",
            message="Feed heartbeat registered.",
            details={"heartbeat_time": heartbeat_time.isoformat()}
        )

    # -------------------------------------------------------------------------
    # SAFETY CONTROL: MANUAL PAUSE / RESUME
    # -------------------------------------------------------------------------
    # Manual pause is important because the operator sometimes needs to stop
    # execution without shutting the whole application down.
    # -------------------------------------------------------------------------
    def pause_execution(self) -> None:
        self.manual_pause = True
        self._log_event(
            event_type="MANUAL_PAUSE_SET",
            message="Execution manually paused by operator."
        )

    def resume_execution(self) -> None:
        self.manual_pause = False
        self._log_event(
            event_type="MANUAL_PAUSE_CLEARED",
            message="Execution manual pause cleared by operator."
        )

    # -------------------------------------------------------------------------
    # SAFETY CONTROL: DAILY LOSS TRACKING
    # -------------------------------------------------------------------------
    # This is session-level restraint. Once the realised daily loss breaches the
    # configured threshold, execution enters a killed state.
    # -------------------------------------------------------------------------
    def record_closed_trade_pnl(self, pnl: float, now: Optional[datetime] = None) -> None:
        now = now or datetime.now(timezone.utc)
        self._roll_day_if_needed(now)

        self.daily_realized_pnl += pnl

        self._log_event(
            event_type="REALIZED_PNL_RECORDED",
            message="Closed trade P&L recorded.",
            details={
                "pnl": pnl,
                "daily_realized_pnl": self.daily_realized_pnl,
                "max_daily_loss": self.safety_config.max_daily_loss
            }
        )

        if self.daily_realized_pnl <= -abs(self.safety_config.max_daily_loss):
            self._log_event(
                event_type="DAILY_LOSS_KILL_SWITCH_TRIGGERED",
                message="Daily loss limit breached. Execution enters killed state.",
                details={
                    "daily_realized_pnl": self.daily_realized_pnl,
                    "max_daily_loss": self.safety_config.max_daily_loss
                }
            )

    # -------------------------------------------------------------------------
    # FEED AGE / STALE FEED LOGIC
    # -------------------------------------------------------------------------
    # If we do not have a heartbeat, or the heartbeat is too old, the feed is
    # treated as stale and execution should not act.
    # -------------------------------------------------------------------------
    def _feed_age_seconds(self, now: datetime) -> Optional[float]:
        if self.feed_last_heartbeat is None:
            return None
        return (now - self.feed_last_heartbeat).total_seconds()

    def _feed_is_stale(self, now: datetime) -> bool:
        age = self._feed_age_seconds(now)

        # No heartbeat at all is treated as unsafe.
        if age is None:
            return True

        return age > self.safety_config.max_feed_staleness_seconds

    # -------------------------------------------------------------------------
    # SAFETY SNAPSHOT
    # -------------------------------------------------------------------------
    # This converts a messy internal condition set into one explicit operating view.
    # The output is designed to be useful for logs, dashboards, and demos.
    # -------------------------------------------------------------------------
    def get_safety_snapshot(self, now: Optional[datetime] = None) -> SafetySnapshot:
        now = now or datetime.now(timezone.utc)
        self._roll_day_if_needed(now)

        feed_age = self._feed_age_seconds(now)
        feed_stale = self._feed_is_stale(now)

        # Hard kill state takes priority.
        if self.daily_realized_pnl <= -abs(self.safety_config.max_daily_loss):
            safety_mode = ExecutionSafetyMode.KILLED
            pause_reason = PauseReason.DAILY_LOSS_LIMIT

        # Manual pause takes priority over transient pauses because it is an
        # operator instruction rather than an inferred system state.
        elif self.manual_pause:
            safety_mode = ExecutionSafetyMode.PAUSED
            pause_reason = PauseReason.MANUAL_PAUSE

        elif not self.connected:
            safety_mode = ExecutionSafetyMode.PAUSED
            pause_reason = PauseReason.DISCONNECTED

        elif feed_stale:
            safety_mode = ExecutionSafetyMode.PAUSED
            pause_reason = PauseReason.FEED_STALE

        else:
            safety_mode = ExecutionSafetyMode.RUNNING
            pause_reason = PauseReason.NONE

        return SafetySnapshot(
            timestamp=now,
            safety_mode=safety_mode,
            pause_reason=pause_reason,
            connected=self.connected,
            feed_age_seconds=feed_age,
            feed_is_stale=feed_stale,
            manual_pause=self.manual_pause,
            daily_realized_pnl=self.daily_realized_pnl,
            max_daily_loss=self.safety_config.max_daily_loss
        )

    # -------------------------------------------------------------------------
    # PRE-SUBMISSION SAFETY CHECK
    # -------------------------------------------------------------------------
    # This is the key gate for the lesson.
    # Even approved decisions must pass execution safety before an order exists.
    # -------------------------------------------------------------------------
    def _can_submit(self, now: datetime) -> SafetySnapshot:
        snapshot = self.get_safety_snapshot(now=now)
        return snapshot

    # -------------------------------------------------------------------------
    # ORDER CREATION AND PAPER FILL
    # -------------------------------------------------------------------------
    # For the lesson, we keep the fill model simple:
    # if safety is healthy, the order is submitted, acknowledged, and filled.
    # This keeps the lesson focused on safety controls.
    # -------------------------------------------------------------------------
    def submit_approved_decision(
        self,
        decision: ApprovedDecision,
        now: Optional[datetime] = None
    ) -> ExecutionResponse:
        now = now or datetime.now(timezone.utc)
        self._roll_day_if_needed(now)

        snapshot = self._can_submit(now=now)

        # If the engine is paused or killed, the decision is blocked BEFORE any
        # order object should be treated as active in the system.
        if snapshot.safety_mode != ExecutionSafetyMode.RUNNING:
            block_reason = snapshot.pause_reason.value

            self._log_event(
                event_type="EXECUTION_BLOCKED",
                message=f"Decision blocked by execution safety: {block_reason}",
                symbol=decision.symbol,
                decision_id=decision.decision_id,
                details={
                    "block_reason": block_reason,
                    "safety_mode": snapshot.safety_mode.value,
                    "feed_age_seconds": snapshot.feed_age_seconds,
                    "connected": snapshot.connected,
                    "daily_realized_pnl": snapshot.daily_realized_pnl
                }
            )

            return ExecutionResponse(
                accepted=False,
                execution_state="BLOCKED",
                message=f"Execution blocked by safety control: {block_reason}",
                order_id=None,
                block_reason=block_reason,
                safety_snapshot=snapshot
            )

        # If safe, create the order.
        order_id = str(uuid.uuid4())[:8]
        order = PaperOrder(
            order_id=order_id,
            decision_id=decision.decision_id,
            symbol=decision.symbol,
            side=decision.side,
            quantity=decision.quantity,
            intended_price=decision.intended_price,
            created_at=now
        )
        self.orders[order.order_id] = order

        self._log_event(
            event_type="ORDER_SUBMITTED",
            message="Paper order submitted.",
            symbol=order.symbol,
            order_id=order.order_id,
            decision_id=order.decision_id,
            details={
                "status": order.status.value,
                "side": order.side.value,
                "quantity": order.quantity,
                "intended_price": order.intended_price
            }
        )

        # In this teaching file we acknowledge immediately.
        order.status = OrderStatus.ACKNOWLEDGED
        self._log_event(
            event_type="ORDER_ACKNOWLEDGED",
            message="Paper order acknowledged.",
            symbol=order.symbol,
            order_id=order.order_id,
            decision_id=order.decision_id,
            details={"status": order.status.value}
        )

        # Then fill immediately to keep the lesson focused on the safety gate.
        order.status = OrderStatus.FILLED
        order.filled_quantity = order.quantity
        order.average_fill_price = order.intended_price

        self._update_position_from_fill(order)

        self._log_event(
            event_type="ORDER_FILLED",
            message="Paper order filled.",
            symbol=order.symbol,
            order_id=order.order_id,
            decision_id=order.decision_id,
            details={
                "status": order.status.value,
                "filled_quantity": order.filled_quantity,
                "average_fill_price": order.average_fill_price
            }
        )

        return ExecutionResponse(
            accepted=True,
            execution_state=order.status.value,
            message="Execution accepted and paper-filled.",
            order_id=order.order_id,
            block_reason=None,
            safety_snapshot=snapshot
        )

    # -------------------------------------------------------------------------
    # POSITION UPDATE
    # -------------------------------------------------------------------------
    # This section keeps the paper position state aligned with fills.
    # We use a simple signed-quantity model for clarity.
    # -------------------------------------------------------------------------
    def _update_position_from_fill(self, order: PaperOrder) -> None:
        position = self.positions.get(order.symbol)

        if position is None:
            position = PositionState(symbol=order.symbol)
            self.positions[order.symbol] = position

        signed_fill_qty = order.filled_quantity if order.side == Side.BUY else -order.filled_quantity

        # If position is flat, this fill opens a new position cleanly.
        if position.quantity == 0:
            position.quantity = signed_fill_qty
            position.average_entry_price = float(order.average_fill_price or 0.0)
            return

        # If fill is in the same direction, update weighted average entry.
        if (position.quantity > 0 and signed_fill_qty > 0) or (position.quantity < 0 and signed_fill_qty < 0):
            new_total_qty = abs(position.quantity) + abs(signed_fill_qty)
            old_value = abs(position.quantity) * position.average_entry_price
            new_value = abs(signed_fill_qty) * float(order.average_fill_price or 0.0)
            position.average_entry_price = (old_value + new_value) / new_total_qty
            position.quantity += signed_fill_qty
            return

        # If fill is in the opposite direction, reduce or flip the position.
        # We keep the logic simple because this lesson is about safety, not advanced OMS netting.
        position.quantity += signed_fill_qty

        if position.quantity == 0:
            position.average_entry_price = 0.0
        elif (position.quantity > 0 and signed_fill_qty > 0) or (position.quantity < 0 and signed_fill_qty < 0):
            # Already handled above, kept here only for defensive clarity.
            pass
        else:
            # If the trade flipped the position through zero, the remainder opens a new book.
            position.average_entry_price = float(order.average_fill_price or 0.0)

    # -------------------------------------------------------------------------
    # INSPECTION HELPERS FOR DEMO / DASHBOARD / DEBUGGING
    # -------------------------------------------------------------------------
    def get_position_snapshot(self) -> List[Dict[str, object]]:
        return [asdict(position) for position in self.positions.values()]

    def get_order_snapshot(self) -> List[Dict[str, object]]:
        return [
            {
                "order_id": order.order_id,
                "decision_id": order.decision_id,
                "symbol": order.symbol,
                "side": order.side.value,
                "quantity": order.quantity,
                "intended_price": order.intended_price,
                "status": order.status.value,
                "filled_quantity": order.filled_quantity,
                "average_fill_price": order.average_fill_price,
                "created_at": order.created_at.isoformat()
            }
            for order in self.orders.values()
        ]

    def get_recent_events(self) -> List[Dict[str, object]]:
        return [
            {
                "timestamp": event.timestamp.isoformat(),
                "event_type": event.event_type,
                "message": event.message,
                "symbol": event.symbol,
                "order_id": event.order_id,
                "decision_id": event.decision_id,
                "details": event.details
            }
            for event in self.events
        ]


# =============================================================================
# DEMO HELPERS
# =============================================================================
# The lesson is stronger if students can run one file and see the exact states.
# =============================================================================

def make_decision(
    symbol: str,
    side: Side,
    quantity: int,
    price: float,
    stop_price: Optional[float],
    rationale: str
) -> ApprovedDecision:
    return ApprovedDecision(
        decision_id=str(uuid.uuid4())[:8],
        symbol=symbol,
        side=side,
        quantity=quantity,
        intended_price=price,
        stop_price=stop_price,
        rationale=rationale
    )


def print_response(label: str, response: ExecutionResponse) -> None:
    print("\n" + "=" * 90)
    print(label)
    print("=" * 90)
    print(f"accepted           : {response.accepted}")
    print(f"execution_state    : {response.execution_state}")
    print(f"message            : {response.message}")
    print(f"order_id           : {response.order_id}")
    print(f"block_reason       : {response.block_reason}")

    snapshot = response.safety_snapshot
    print("safety_snapshot    :")
    print(f"  safety_mode      : {snapshot.safety_mode.value}")
    print(f"  pause_reason     : {snapshot.pause_reason.value}")
    print(f"  connected        : {snapshot.connected}")
    print(f"  feed_age_seconds : {snapshot.feed_age_seconds}")
    print(f"  feed_is_stale    : {snapshot.feed_is_stale}")
    print(f"  manual_pause     : {snapshot.manual_pause}")
    print(f"  daily_realized   : {snapshot.daily_realized_pnl}")
    print(f"  max_daily_loss   : {snapshot.max_daily_loss}")


def run_demo() -> None:
    engine = PaperExecutionEngine(
        safety_config=SafetyConfig(
            max_daily_loss=500.0,
            max_feed_staleness_seconds=30
        )
    )

    base_time = datetime.now(timezone.utc)

    # -------------------------------------------------------------------------
    # CASE 1: Healthy system -> execution allowed
    # -------------------------------------------------------------------------
    engine.register_feed_heartbeat(base_time)

    decision_1 = make_decision(
        symbol="AAPL",
        side=Side.BUY,
        quantity=10,
        price=210.25,
        stop_price=207.00,
        rationale="Healthy state demo"
    )
    response_1 = engine.submit_approved_decision(decision_1, now=base_time)
    print_response("CASE 1 - HEALTHY SYSTEM / ORDER ACCEPTED", response_1)

    # -------------------------------------------------------------------------
    # CASE 2: Feed goes stale -> execution blocked
    # -------------------------------------------------------------------------
    stale_time = base_time + timedelta(seconds=45)

    decision_2 = make_decision(
        symbol="AAPL",
        side=Side.BUY,
        quantity=5,
        price=211.00,
        stop_price=208.50,
        rationale="Should be blocked because feed is stale"
    )
    response_2 = engine.submit_approved_decision(decision_2, now=stale_time)
    print_response("CASE 2 - STALE FEED / ORDER BLOCKED", response_2)

    # -------------------------------------------------------------------------
    # CASE 3: Feed heartbeat restored -> execution allowed again
    # -------------------------------------------------------------------------
    restored_time = stale_time + timedelta(seconds=1)
    engine.register_feed_heartbeat(restored_time)

    decision_3 = make_decision(
        symbol="MSFT",
        side=Side.BUY,
        quantity=8,
        price=415.50,
        stop_price=410.00,
        rationale="Fresh heartbeat restored"
    )
    response_3 = engine.submit_approved_decision(decision_3, now=restored_time)
    print_response("CASE 3 - FRESH HEARTBEAT RESTORED / ORDER ACCEPTED", response_3)

    # -------------------------------------------------------------------------
    # CASE 4: Connection lost -> execution blocked
    # -------------------------------------------------------------------------
    disconnect_time = restored_time + timedelta(seconds=5)
    engine.set_connection_status(False)

    decision_4 = make_decision(
        symbol="NVDA",
        side=Side.BUY,
        quantity=3,
        price=920.00,
        stop_price=905.00,
        rationale="Should be blocked because engine is disconnected"
    )
    response_4 = engine.submit_approved_decision(decision_4, now=disconnect_time)
    print_response("CASE 4 - DISCONNECTED / ORDER BLOCKED", response_4)

    # Restore connection for next case
    engine.set_connection_status(True)
    engine.register_feed_heartbeat(disconnect_time + timedelta(seconds=1))

    # -------------------------------------------------------------------------
    # CASE 5: Manual pause -> execution blocked
    # -------------------------------------------------------------------------
    pause_time = disconnect_time + timedelta(seconds=2)
    engine.pause_execution()

    decision_5 = make_decision(
        symbol="TSLA",
        side=Side.SELL,
        quantity=4,
        price=172.40,
        stop_price=176.00,
        rationale="Should be blocked because operator paused execution"
    )
    response_5 = engine.submit_approved_decision(decision_5, now=pause_time)
    print_response("CASE 5 - MANUAL PAUSE / ORDER BLOCKED", response_5)

    # Resume for next case
    engine.resume_execution()
    engine.register_feed_heartbeat(pause_time + timedelta(seconds=1))

    # -------------------------------------------------------------------------
    # CASE 6: Daily loss kill switch -> execution blocked
    # -------------------------------------------------------------------------
    kill_time = pause_time + timedelta(seconds=3)

    # Simulate a bad day.
    engine.record_closed_trade_pnl(-300.0, now=kill_time)
    engine.record_closed_trade_pnl(-250.0, now=kill_time)

    decision_6 = make_decision(
        symbol="AMZN",
        side=Side.BUY,
        quantity=2,
        price=182.75,
        stop_price=179.00,
        rationale="Should be blocked because daily loss kill switch is active"
    )
    response_6 = engine.submit_approved_decision(decision_6, now=kill_time)
    print_response("CASE 6 - DAILY LOSS KILL SWITCH / ORDER BLOCKED", response_6)

    # -------------------------------------------------------------------------
    # FINAL SNAPSHOTS
    # -------------------------------------------------------------------------
    print("\n" + "=" * 90)
    print("FINAL POSITION SNAPSHOT")
    print("=" * 90)
    for row in engine.get_position_snapshot():
        print(row)

    print("\n" + "=" * 90)
    print("FINAL ORDER SNAPSHOT")
    print("=" * 90)
    for row in engine.get_order_snapshot():
        print(row)

    print("\n" + "=" * 90)
    print("RECENT EXECUTION EVENTS")
    print("=" * 90)
    for event in engine.get_recent_events():
        print(event)


if __name__ == "__main__":
    run_demo()