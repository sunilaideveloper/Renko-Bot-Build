from dataclasses import dataclass, asdict, field
from enum import Enum
from typing import List, Optional
from datetime import datetime
import uuid


# ============================================================
# MODULE 7 - LESSON 1
# WHAT THE EXECUTION LAYER ACTUALLY DOES
# ------------------------------------------------------------
# PURPOSE
# This teaching file demonstrates the ARCHITECTURAL ROLE of the
# execution layer.
#
# It shows:
# 1. Strategy / risk do NOT directly place orders
# 2. Execution consumes a final risk verdict
# 3. Execution decides whether action is allowed
# 4. Execution converts approved intent into an order request
# 5. Execution emits events that feed:
#    - state
#    - logs
#    - dashboard visibility
#
# IMPORTANT
# This is NOT the full PaperSim loop yet.
# That belongs in Module 7 Lesson 2.
#
# Lesson 1 is about understanding the action layer properly.
# ============================================================


# ============================================================
# ENUMS
# ------------------------------------------------------------
# These make the state transitions and outputs much clearer.
# ============================================================

class Direction(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


class RiskVerdictStatus(str, Enum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    REDUCED_SIZE = "REDUCED_SIZE"
    BLOCKED_BY_LIMIT = "BLOCKED_BY_LIMIT"
    BLOCKED_BY_EXPOSURE = "BLOCKED_BY_EXPOSURE"


class ExecutionActionType(str, Enum):
    NO_ACTION = "NO_ACTION"
    SUBMIT_ORDER = "SUBMIT_ORDER"


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"


class ExecutionEventType(str, Enum):
    NO_ACTION = "NO_ACTION"
    EXECUTION_REQUEST_CREATED = "EXECUTION_REQUEST_CREATED"
    ORDER_SUBMITTED = "ORDER_SUBMITTED"
    ORDER_RECORDED_IN_STATE = "ORDER_RECORDED_IN_STATE"


# ============================================================
# INPUT OBJECTS
# ------------------------------------------------------------
# These are the objects being handed into execution.
# ============================================================

@dataclass
class TradeIntent:
    """
    Proposed trade coming out of strategy + risk.

    This object tells execution what the system wanted to do.
    It is still not an order.
    """
    symbol: str
    direction: Direction
    entry_reference_price: float
    setup_name: str


@dataclass
class RiskVerdict:
    """
    Final output of the risk layer.

    This is what execution consumes.

    execution_allowed:
        True  -> execution may convert this into action
        False -> execution must do nothing
    """
    status: RiskVerdictStatus
    approved: bool
    execution_allowed: bool
    requested_units: int
    final_units: int
    requested_risk_money: float
    final_risk_money: float
    summary: str
    reasons: List[str]
    notes: List[str]
    trade_intent: TradeIntent


# ============================================================
# EXECUTION OBJECTS
# ------------------------------------------------------------
# These are objects created BY the execution layer.
# ============================================================

@dataclass
class ExecutionRequest:
    """
    Structured request created by the execution layer.

    This is the bridge between:
    - an approved risk decision
    - a formal order instruction

    order_id:
        Unique execution-layer identifier
    """
    order_id: str
    action_type: ExecutionActionType
    symbol: str
    side: Optional[OrderSide]
    quantity: int
    order_type: Optional[OrderType]
    reference_price: Optional[float]
    source_setup: str
    source_risk_status: str


@dataclass
class OrderRecord:
    """
    Order record stored in state.

    In Lesson 1 we only record the initial submitted order.
    Full lifecycle states come later in Module 7.
    """
    order_id: str
    symbol: str
    side: OrderSide
    quantity: int
    order_type: OrderType
    submit_time: str
    status: str
    source_setup: str


@dataclass
class ExecutionEvent:
    """
    Event emitted by the execution layer.

    These events are what later feed:
    - logs
    - dashboard views
    - audit trails
    - replay tools
    """
    event_id: str
    event_type: ExecutionEventType
    order_id: Optional[str]
    timestamp: str
    message: str


@dataclass
class ExecutionState:
    """
    Simplified execution state for Lesson 1.

    This is not the full portfolio layer.
    It is just enough to prove that execution updates visible
    state instead of acting invisibly.
    """
    submitted_orders: List[OrderRecord] = field(default_factory=list)
    event_log: List[ExecutionEvent] = field(default_factory=list)


# ============================================================
# UTILITY HELPERS
# ============================================================

def now_iso() -> str:
    """
    Return a clean ISO timestamp for demo events.
    """
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def new_id(prefix: str) -> str:
    """
    Create a compact unique ID for orders and events.
    """
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


# ============================================================
# EXECUTION LAYER - CORE LESSON 1 LOGIC
# ------------------------------------------------------------
# This is the heart of the lesson.
#
# It proves the architecture:
# - execution consumes the risk verdict
# - execution decides whether action is allowed
# - execution creates structured order intent
# - execution emits events and updates state
# ============================================================

def build_execution_request_from_risk_verdict(risk_verdict: RiskVerdict) -> ExecutionRequest:
    """
    Translate a risk verdict into an execution request.

    IMPORTANT:
    An approved decision is still not an order.
    Execution must translate that permission into a structured
    action request first.
    """
    if not risk_verdict.execution_allowed or not risk_verdict.approved or risk_verdict.final_units <= 0:
        return ExecutionRequest(
            order_id=new_id("noact"),
            action_type=ExecutionActionType.NO_ACTION,
            symbol=risk_verdict.trade_intent.symbol,
            side=None,
            quantity=0,
            order_type=None,
            reference_price=None,
            source_setup=risk_verdict.trade_intent.setup_name,
            source_risk_status=risk_verdict.status.value
        )

    # Translate direction into an executable side
    side = OrderSide.BUY if risk_verdict.trade_intent.direction == Direction.LONG else OrderSide.SELL

    return ExecutionRequest(
        order_id=new_id("ord"),
        action_type=ExecutionActionType.SUBMIT_ORDER,
        symbol=risk_verdict.trade_intent.symbol,
        side=side,
        quantity=risk_verdict.final_units,
        order_type=OrderType.MARKET,
        reference_price=risk_verdict.trade_intent.entry_reference_price,
        source_setup=risk_verdict.trade_intent.setup_name,
        source_risk_status=risk_verdict.status.value
    )


def emit_event(state: ExecutionState, event_type: ExecutionEventType, order_id: Optional[str], message: str) -> None:
    """
    Append an execution event to the state event log.

    This makes execution behaviour visible instead of hidden.
    """
    state.event_log.append(
        ExecutionEvent(
            event_id=new_id("evt"),
            event_type=event_type,
            order_id=order_id,
            timestamp=now_iso(),
            message=message
        )
    )


def record_submitted_order(state: ExecutionState, request: ExecutionRequest) -> OrderRecord:
    """
    Record a submitted order in execution state.

    We keep this simple in Lesson 1:
    - one record
    - one initial status
    - no fills yet
    """
    order = OrderRecord(
        order_id=request.order_id,
        symbol=request.symbol,
        side=request.side,
        quantity=request.quantity,
        order_type=request.order_type,
        submit_time=now_iso(),
        status="SUBMITTED",
        source_setup=request.source_setup
    )
    state.submitted_orders.append(order)
    return order


def process_risk_verdict_through_execution(
    risk_verdict: RiskVerdict,
    state: ExecutionState
) -> ExecutionRequest:
    """
    Main Lesson 1 execution flow.

    Flow:
    1. Receive final risk verdict
    2. Build execution request
    3. If no action -> emit no-action event
    4. If approved -> emit request-created event
    5. Record submitted order in state
    6. Emit submitted / state-record events
    """
    request = build_execution_request_from_risk_verdict(risk_verdict)

    if request.action_type == ExecutionActionType.NO_ACTION:
        emit_event(
            state=state,
            event_type=ExecutionEventType.NO_ACTION,
            order_id=request.order_id,
            message=(
                f"No execution action taken for {request.symbol}. "
                f"Risk status = {risk_verdict.status.value}. "
                f"Reason summary: {risk_verdict.summary}"
            )
        )
        return request

    # Execution request created
    emit_event(
        state=state,
        event_type=ExecutionEventType.EXECUTION_REQUEST_CREATED,
        order_id=request.order_id,
        message=(
            f"Execution request created for {request.symbol} "
            f"{request.side.value} {request.quantity} via {request.order_type.value}."
        )
    )

    # Order submitted
    emit_event(
        state=state,
        event_type=ExecutionEventType.ORDER_SUBMITTED,
        order_id=request.order_id,
        message=(
            f"Order submitted for {request.symbol} "
            f"{request.side.value} {request.quantity}."
        )
    )

    # Order recorded in visible state
    order = record_submitted_order(state, request)

    emit_event(
        state=state,
        event_type=ExecutionEventType.ORDER_RECORDED_IN_STATE,
        order_id=order.order_id,
        message=(
            f"Order {order.order_id} recorded in execution state "
            f"with status {order.status}."
        )
    )

    return request


# ============================================================
# DISPLAY HELPERS
# ------------------------------------------------------------
# These keep the console walkthrough readable for students.
# ============================================================

def print_separator(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_risk_verdict(risk_verdict: RiskVerdict) -> None:
    print("RISK VERDICT INPUT")
    print(f"status: {risk_verdict.status.value}")
    print(f"approved: {risk_verdict.approved}")
    print(f"execution_allowed: {risk_verdict.execution_allowed}")
    print(f"requested_units: {risk_verdict.requested_units}")
    print(f"final_units: {risk_verdict.final_units}")
    print(f"requested_risk_money: ${risk_verdict.requested_risk_money:.2f}")
    print(f"final_risk_money: ${risk_verdict.final_risk_money:.2f}")
    print(f"summary: {risk_verdict.summary}")
    print(f"trade_intent: {asdict(risk_verdict.trade_intent)}")


def print_execution_request(request: ExecutionRequest) -> None:
    print("\nEXECUTION REQUEST")
    for key, value in asdict(request).items():
        print(f"{key}: {value}")


def print_execution_state(state: ExecutionState) -> None:
    print("\nEXECUTION STATE SNAPSHOT")

    print(f"submitted_orders_count: {len(state.submitted_orders)}")
    if state.submitted_orders:
        print("submitted_orders:")
        for order in state.submitted_orders:
            print(f"  - {asdict(order)}")
    else:
        print("submitted_orders: []")

    print(f"\nevent_log_count: {len(state.event_log)}")
    if state.event_log:
        print("event_log:")
        for event in state.event_log:
            print(f"  - {asdict(event)}")
    else:
        print("event_log: []")


# ============================================================
# DEMO CASES
# ------------------------------------------------------------
# We show two clean Lesson 1 examples:
#
# 1. APPROVED -> execution creates and records an order
# 2. BLOCKED  -> execution emits a no-action event
#
# This is enough to prove the architectural role of execution.
# ============================================================

def build_demo_approved_verdict() -> RiskVerdict:
    """
    Build a clean approved verdict for demo purposes.
    """
    trade_intent = TradeIntent(
        symbol="MES",
        direction=Direction.LONG,
        entry_reference_price=5100.00,
        setup_name="renko_pullback_continuation"
    )

    return RiskVerdict(
        status=RiskVerdictStatus.APPROVED,
        approved=True,
        execution_allowed=True,
        requested_units=4,
        final_units=4,
        requested_risk_money=200.0,
        final_risk_money=200.0,
        summary="Trade approved as proposed. Final size = 4. Final risk = $200.00.",
        reasons=[],
        notes=["All risk checks passed cleanly."],
        trade_intent=trade_intent
    )


def build_demo_blocked_verdict() -> RiskVerdict:
    """
    Build a blocked verdict for demo purposes.
    """
    trade_intent = TradeIntent(
        symbol="MES",
        direction=Direction.LONG,
        entry_reference_price=5100.00,
        setup_name="renko_pullback_continuation"
    )

    return RiskVerdict(
        status=RiskVerdictStatus.BLOCKED_BY_LIMIT,
        approved=False,
        execution_allowed=False,
        requested_units=4,
        final_units=0,
        requested_risk_money=200.0,
        final_risk_money=0.0,
        summary="Trade blocked by account limit. Final size = 0. Reason: Daily loss limit breached.",
        reasons=["Daily loss limit breached: $550.00 >= $500.00"],
        notes=["Account-level hard stop is active."],
        trade_intent=trade_intent
    )


def run_demo_case(title: str, risk_verdict: RiskVerdict) -> None:
    """
    Run one execution-layer walkthrough case.
    """
    state = ExecutionState()

    print_separator(title)
    print_risk_verdict(risk_verdict)

    request = process_risk_verdict_through_execution(
        risk_verdict=risk_verdict,
        state=state
    )

    print_execution_request(request)
    print_execution_state(state)


def main() -> None:
    # Case 1: trade approved -> execution acts
    approved_verdict = build_demo_approved_verdict()
    run_demo_case(
        title="CASE 1 - APPROVED RISK VERDICT -> EXECUTION CREATES ORDER",
        risk_verdict=approved_verdict
    )

    # Case 2: trade blocked -> execution does not act
    blocked_verdict = build_demo_blocked_verdict()
    run_demo_case(
        title="CASE 2 - BLOCKED RISK VERDICT -> EXECUTION EMITS NO-ACTION EVENT",
        risk_verdict=blocked_verdict
    )


if __name__ == "__main__":
    main()