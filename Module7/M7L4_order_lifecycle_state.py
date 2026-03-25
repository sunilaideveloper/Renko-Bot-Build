from dataclasses import dataclass, asdict, field
from enum import Enum
from typing import Dict, List, Optional
from datetime import datetime
import uuid


# ============================================================
# MODULE 7 - LESSON 4
# MANAGE ORDER LIFECYCLE AND STATE
# ------------------------------------------------------------
# PURPOSE
# This teaching file demonstrates a proper explicit order
# lifecycle model for the execution layer.
#
# It covers:
# - submit
# - acknowledge
# - partial fill
# - fill
# - reject
# - cancel
# - reconcile
#
# The goal is NOT broker integration.
# The goal is to make order state explicit, trackable, and
# visible to the rest of the bot.
# ============================================================


# ============================================================
# ENUMS
# ============================================================

class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"


class OrderStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class LifecycleEventType(str, Enum):
    ORDER_SUBMITTED = "ORDER_SUBMITTED"
    ORDER_ACKNOWLEDGED = "ORDER_ACKNOWLEDGED"
    ORDER_PARTIALLY_FILLED = "ORDER_PARTIALLY_FILLED"
    ORDER_FILLED = "ORDER_FILLED"
    ORDER_REJECTED = "ORDER_REJECTED"
    ORDER_CANCELLED = "ORDER_CANCELLED"
    ORDER_RECONCILED = "ORDER_RECONCILED"


# ============================================================
# INPUT OBJECTS
# ------------------------------------------------------------
# These represent the approved decision entering execution.
# ============================================================

@dataclass
class ApprovedExecutionDecision:
    """
    Final approved action entering the lifecycle engine.

    This lesson assumes:
    - strategy already proposed the trade
    - risk already approved the trade
    - execution is now managing order state
    """
    symbol: str
    side: OrderSide
    quantity: int
    order_type: OrderType
    reference_price: float
    setup_name: str
    strategy_decision_id: str
    risk_decision_id: str
    risk_summary: str


# ============================================================
# LIFECYCLE / STATE OBJECTS
# ============================================================

@dataclass
class FillRecord:
    """
    One fill event against an order.

    A single order may have:
    - zero fills
    - one full fill
    - several partial fills

    The order state should derive its cumulative fill picture
    from these fill records.
    """
    fill_id: str
    quantity: int
    fill_price: float
    timestamp: str


@dataclass
class LifecycleHistoryEntry:
    """
    Human-readable lifecycle history entry.

    This helps the order tell its own story clearly.
    """
    timestamp: str
    status: str
    message: str


@dataclass
class LifecycleOrder:
    """
    Explicit order lifecycle object.

    This is the heart of the lesson.

    Fields the student should care about:
    - status
    - cumulative_filled_qty
    - remaining_qty
    - average_fill_price
    - external_order_id
    - reject_reason / cancel_reason
    - reconciliation_notes
    - lifecycle_history
    """
    order_id: str
    symbol: str
    side: OrderSide
    quantity_requested: int
    order_type: OrderType
    status: OrderStatus
    submit_time: str
    reference_price: float
    source_setup: str
    strategy_decision_id: str
    risk_decision_id: str
    risk_summary: str

    external_order_id: Optional[str] = None
    cumulative_filled_qty: int = 0
    average_fill_price: float = 0.0
    fills: List[FillRecord] = field(default_factory=list)

    reject_reason: Optional[str] = None
    cancel_reason: Optional[str] = None
    reconciliation_notes: List[str] = field(default_factory=list)

    last_update_time: Optional[str] = None
    lifecycle_history: List[LifecycleHistoryEntry] = field(default_factory=list)

    @property
    def remaining_qty(self) -> int:
        """
        Quantity still open on the order.
        """
        return max(0, self.quantity_requested - self.cumulative_filled_qty)

    @property
    def is_terminal(self) -> bool:
        """
        Terminal order states for this lesson.
        """
        return self.status in {
            OrderStatus.FILLED,
            OrderStatus.REJECTED,
            OrderStatus.CANCELLED,
        }


@dataclass
class LifecycleEvent:
    """
    Visible execution-lifecycle event.

    These are useful for:
    - logs
    - dashboards
    - audit trails
    - replay tools
    """
    event_id: str
    event_type: LifecycleEventType
    order_id: str
    timestamp: str
    message: str


# ============================================================
# HELPERS
# ============================================================

def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


# ============================================================
# ORDER LIFECYCLE ENGINE
# ------------------------------------------------------------
# This engine owns lifecycle state and enforces sensible
# transitions for the lesson.
# ============================================================

class OrderLifecycleEngine:
    """
    Explicit lifecycle-state engine for Lesson 4.

    The engine stores:
    - orders
    - lifecycle events

    And provides explicit methods for:
    - submit
    - acknowledge
    - partial fill
    - fill
    - reject
    - cancel
    - reconcile
    """

    def __init__(self) -> None:
        self.orders: Dict[str, LifecycleOrder] = {}
        self.events: List[LifecycleEvent] = []

    # --------------------------------------------------------
    # INTERNAL EVENT / HISTORY HELPERS
    # --------------------------------------------------------
    def _emit(self, event_type: LifecycleEventType, order_id: str, message: str) -> None:
        """
        Emit a visible lifecycle event.
        """
        self.events.append(
            LifecycleEvent(
                event_id=new_id("evt"),
                event_type=event_type,
                order_id=order_id,
                timestamp=now_iso(),
                message=message
            )
        )

    def _add_history(self, order: LifecycleOrder, message: str) -> None:
        """
        Append one lifecycle history entry to the order.
        """
        ts = now_iso()
        order.last_update_time = ts
        order.lifecycle_history.append(
            LifecycleHistoryEntry(
                timestamp=ts,
                status=order.status.value,
                message=message
            )
        )

    def _get_order(self, order_id: str) -> LifecycleOrder:
        if order_id not in self.orders:
            raise KeyError(f"Order {order_id} does not exist.")
        return self.orders[order_id]

    def _assert_not_terminal(self, order: LifecycleOrder) -> None:
        if order.is_terminal:
            raise ValueError(
                f"Order {order.order_id} is already in terminal state {order.status.value}."
            )

    # --------------------------------------------------------
    # SUBMIT
    # --------------------------------------------------------
    def submit_order(self, decision: ApprovedExecutionDecision) -> LifecycleOrder:
        """
        Create a new lifecycle order in SUBMITTED state.

        This represents:
        - the bot has issued the order instruction
        - the order now exists in execution state
        """
        order = LifecycleOrder(
            order_id=new_id("ord"),
            symbol=decision.symbol,
            side=decision.side,
            quantity_requested=decision.quantity,
            order_type=decision.order_type,
            status=OrderStatus.SUBMITTED,
            submit_time=now_iso(),
            reference_price=decision.reference_price,
            source_setup=decision.setup_name,
            strategy_decision_id=decision.strategy_decision_id,
            risk_decision_id=decision.risk_decision_id,
            risk_summary=decision.risk_summary,
        )

        self.orders[order.order_id] = order
        self._add_history(order, "Order submitted into execution lifecycle.")
        self._emit(
            LifecycleEventType.ORDER_SUBMITTED,
            order.order_id,
            f"Order {order.order_id} submitted for {order.symbol} {order.side.value} {order.quantity_requested}."
        )
        return order

    # --------------------------------------------------------
    # ACKNOWLEDGE
    # --------------------------------------------------------
    def acknowledge_order(self, order_id: str, external_order_id: Optional[str] = None) -> LifecycleOrder:
        """
        Move order from SUBMITTED to ACKNOWLEDGED.

        This represents:
        - the backend / OMS has accepted the order into its own
          order system
        """
        order = self._get_order(order_id)
        self._assert_not_terminal(order)

        if order.status != OrderStatus.SUBMITTED:
            raise ValueError(
                f"Only SUBMITTED orders can be acknowledged. Current status = {order.status.value}."
            )

        order.status = OrderStatus.ACKNOWLEDGED
        order.external_order_id = external_order_id
        self._add_history(order, "Order acknowledged by execution backend.")
        self._emit(
            LifecycleEventType.ORDER_ACKNOWLEDGED,
            order.order_id,
            f"Order {order.order_id} acknowledged. External order ID = {external_order_id}."
        )
        return order

    # --------------------------------------------------------
    # PARTIAL FILL / FULL FILL
    # --------------------------------------------------------
    def apply_fill(self, order_id: str, fill_qty: int, fill_price: float) -> LifecycleOrder:
        """
        Apply a fill against an ACKNOWLEDGED or PARTIALLY_FILLED order.

        This method:
        - creates a fill record
        - updates cumulative fill quantity
        - updates average fill price
        - moves status to PARTIALLY_FILLED or FILLED
        """
        order = self._get_order(order_id)
        self._assert_not_terminal(order)

        if order.status not in {OrderStatus.ACKNOWLEDGED, OrderStatus.PARTIALLY_FILLED}:
            raise ValueError(
                f"Only ACKNOWLEDGED or PARTIALLY_FILLED orders can receive fills. "
                f"Current status = {order.status.value}."
            )

        if fill_qty <= 0:
            raise ValueError("fill_qty must be positive.")

        if fill_qty > order.remaining_qty:
            raise ValueError(
                f"Fill quantity {fill_qty} exceeds remaining quantity {order.remaining_qty}."
            )

        fill = FillRecord(
            fill_id=new_id("fill"),
            quantity=fill_qty,
            fill_price=fill_price,
            timestamp=now_iso()
        )
        order.fills.append(fill)

        # Weighted average fill price across all fills so far
        old_notional = order.average_fill_price * order.cumulative_filled_qty
        new_notional = fill_price * fill_qty
        new_total_qty = order.cumulative_filled_qty + fill_qty

        order.average_fill_price = (old_notional + new_notional) / new_total_qty
        order.cumulative_filled_qty = new_total_qty

        if order.cumulative_filled_qty < order.quantity_requested:
            order.status = OrderStatus.PARTIALLY_FILLED
            self._add_history(
                order,
                f"Partial fill applied: {fill_qty} @ {fill_price:.2f}. Remaining qty = {order.remaining_qty}."
            )
            self._emit(
                LifecycleEventType.ORDER_PARTIALLY_FILLED,
                order.order_id,
                f"Order {order.order_id} partially filled: {fill_qty} @ {fill_price:.2f}. Remaining = {order.remaining_qty}."
            )
        else:
            order.status = OrderStatus.FILLED
            self._add_history(
                order,
                f"Order fully filled. Final fill: {fill_qty} @ {fill_price:.2f}."
            )
            self._emit(
                LifecycleEventType.ORDER_FILLED,
                order.order_id,
                f"Order {order.order_id} fully filled. Average fill price = {order.average_fill_price:.2f}."
            )

        return order

    # --------------------------------------------------------
    # REJECT
    # --------------------------------------------------------
    def reject_order(self, order_id: str, reason: str) -> LifecycleOrder:
        """
        Reject an order.

        For this lesson, rejection is allowed from:
        - SUBMITTED
        - ACKNOWLEDGED

        It is not allowed after partial fill because then the
        order has already executed in part.
        """
        order = self._get_order(order_id)
        self._assert_not_terminal(order)

        if order.status not in {OrderStatus.SUBMITTED, OrderStatus.ACKNOWLEDGED}:
            raise ValueError(
                f"Only SUBMITTED or ACKNOWLEDGED orders can be rejected. Current status = {order.status.value}."
            )

        order.status = OrderStatus.REJECTED
        order.reject_reason = reason
        self._add_history(order, f"Order rejected. Reason: {reason}")
        self._emit(
            LifecycleEventType.ORDER_REJECTED,
            order.order_id,
            f"Order {order.order_id} rejected. Reason: {reason}"
        )
        return order

    # --------------------------------------------------------
    # CANCEL
    # --------------------------------------------------------
    def cancel_order(self, order_id: str, reason: str) -> LifecycleOrder:
        """
        Cancel the remaining open part of an order.

        For this lesson, cancellation is allowed from:
        - SUBMITTED
        - ACKNOWLEDGED
        - PARTIALLY_FILLED

        That means partially filled orders may still have their
        remaining quantity cancelled.
        """
        order = self._get_order(order_id)
        self._assert_not_terminal(order)

        if order.status not in {
            OrderStatus.SUBMITTED,
            OrderStatus.ACKNOWLEDGED,
            OrderStatus.PARTIALLY_FILLED,
        }:
            raise ValueError(
                f"Only SUBMITTED, ACKNOWLEDGED, or PARTIALLY_FILLED orders can be cancelled. "
                f"Current status = {order.status.value}."
            )

        order.status = OrderStatus.CANCELLED
        order.cancel_reason = reason
        self._add_history(order, f"Order cancelled. Reason: {reason}")
        self._emit(
            LifecycleEventType.ORDER_CANCELLED,
            order.order_id,
            f"Order {order.order_id} cancelled. Reason: {reason}"
        )
        return order

    # --------------------------------------------------------
    # RECONCILE
    # --------------------------------------------------------
    def reconcile_order(
        self,
        order_id: str,
        external_status: OrderStatus,
        external_filled_qty: int,
        note: str
    ) -> LifecycleOrder:
        """
        Reconcile local order state with an external / authoritative view.

        This is intentionally simple for teaching:
        - if external status differs from local status, update local
        - if external filled qty differs, update cumulative_filled_qty
        - append reconciliation note and history
        - emit a reconciliation event

        IMPORTANT
        Reconciliation is not just another normal lifecycle state.
        It is a repair action when local truth and external truth
        do not match.
        """
        order = self._get_order(order_id)

        if external_filled_qty < 0 or external_filled_qty > order.quantity_requested:
            raise ValueError(
                f"external_filled_qty must be between 0 and requested quantity {order.quantity_requested}."
            )

        changes: List[str] = []

        if order.status != external_status:
            changes.append(
                f"status corrected from {order.status.value} to {external_status.value}"
            )
            order.status = external_status

        if order.cumulative_filled_qty != external_filled_qty:
            changes.append(
                f"cumulative_filled_qty corrected from {order.cumulative_filled_qty} to {external_filled_qty}"
            )
            order.cumulative_filled_qty = external_filled_qty

        reconciliation_message = (
            f"Reconciliation performed. "
            f"{'; '.join(changes) if changes else 'No state corrections were required.'} "
            f"Note: {note}"
        )

        order.reconciliation_notes.append(reconciliation_message)
        self._add_history(order, reconciliation_message)
        self._emit(
            LifecycleEventType.ORDER_RECONCILED,
            order.order_id,
            reconciliation_message
        )
        return order

    # --------------------------------------------------------
    # SNAPSHOT HELPERS
    # --------------------------------------------------------
    def get_order_snapshot(self, order_id: str) -> dict:
        """
        Return one order snapshot as a plain dictionary.
        """
        order = self._get_order(order_id)
        return asdict(order)

    def get_all_orders(self) -> List[dict]:
        return [asdict(order) for order in self.orders.values()]

    def get_events(self) -> List[dict]:
        return [asdict(event) for event in self.events]


# ============================================================
# DISPLAY HELPERS
# ------------------------------------------------------------
# These make the walkthrough easier to follow on screen.
# ============================================================

def print_separator(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_decision(decision: ApprovedExecutionDecision) -> None:
    print("APPROVED EXECUTION DECISION")
    for key, value in asdict(decision).items():
        print(f"{key}: {value}")


def print_order_snapshot(order: LifecycleOrder) -> None:
    print("\nORDER SNAPSHOT")
    print(f"order_id: {order.order_id}")
    print(f"symbol: {order.symbol}")
    print(f"side: {order.side.value}")
    print(f"quantity_requested: {order.quantity_requested}")
    print(f"status: {order.status.value}")
    print(f"external_order_id: {order.external_order_id}")
    print(f"cumulative_filled_qty: {order.cumulative_filled_qty}")
    print(f"remaining_qty: {order.remaining_qty}")
    print(f"average_fill_price: {order.average_fill_price}")
    print(f"reject_reason: {order.reject_reason}")
    print(f"cancel_reason: {order.cancel_reason}")
    print(f"last_update_time: {order.last_update_time}")

    print("\nFILLS")
    if order.fills:
        for fill in order.fills:
            print(asdict(fill))
    else:
        print("[]")

    print("\nRECONCILIATION NOTES")
    if order.reconciliation_notes:
        for note in order.reconciliation_notes:
            print(f"- {note}")
    else:
        print("[]")

    print("\nLIFECYCLE HISTORY")
    if order.lifecycle_history:
        for entry in order.lifecycle_history:
            print(asdict(entry))
    else:
        print("[]")


def print_events(engine: OrderLifecycleEngine) -> None:
    print("\nEVENTS")
    for event in engine.events:
        print(asdict(event))


# ============================================================
# DEMO DATA
# ------------------------------------------------------------
# We use four clean examples:
#
# 1. normal lifecycle with partial fill -> fill
# 2. reject path
# 3. cancel path
# 4. reconcile path
#
# This demonstrates the explicit lifecycle states clearly.
# ============================================================

def build_demo_decision(setup_name: str, strategy_id: str, risk_id: str) -> ApprovedExecutionDecision:
    return ApprovedExecutionDecision(
        symbol="MES",
        side=OrderSide.BUY,
        quantity=2,
        order_type=OrderType.MARKET,
        reference_price=5100.00,
        setup_name=setup_name,
        strategy_decision_id=strategy_id,
        risk_decision_id=risk_id,
        risk_summary="APPROVED: order allowed by risk layer."
    )


# ============================================================
# MAIN DEMO
# ============================================================

def main() -> None:
    engine = OrderLifecycleEngine()

    # --------------------------------------------------------
    # CASE 1: SUBMIT -> ACKNOWLEDGE -> PARTIAL FILL -> FILL
    # --------------------------------------------------------
    print_separator("CASE 1 - NORMAL LIFECYCLE WITH PARTIAL FILL THEN FULL FILL")
    decision1 = build_demo_decision("renko_pullback_entry", "strat_001", "risk_001")
    print_decision(decision1)

    order1 = engine.submit_order(decision1)
    engine.acknowledge_order(order1.order_id, external_order_id="SIM-1001")
    engine.apply_fill(order1.order_id, fill_qty=1, fill_price=5101.00)
    engine.apply_fill(order1.order_id, fill_qty=1, fill_price=5101.50)
    print_order_snapshot(engine._get_order(order1.order_id))

    # --------------------------------------------------------
    # CASE 2: SUBMIT -> ACKNOWLEDGE -> REJECT
    # --------------------------------------------------------
    print_separator("CASE 2 - REJECT PATH")
    decision2 = build_demo_decision("bad_route_example", "strat_002", "risk_002")
    print_decision(decision2)

    order2 = engine.submit_order(decision2)
    engine.acknowledge_order(order2.order_id, external_order_id="SIM-1002")
    engine.reject_order(order2.order_id, reason="Simulated exchange rejection for teaching example.")
    print_order_snapshot(engine._get_order(order2.order_id))

    # --------------------------------------------------------
    # CASE 3: SUBMIT -> ACKNOWLEDGE -> CANCEL
    # --------------------------------------------------------
    print_separator("CASE 3 - CANCEL PATH")
    decision3 = build_demo_decision("cancel_example", "strat_003", "risk_003")
    print_decision(decision3)

    order3 = engine.submit_order(decision3)
    engine.acknowledge_order(order3.order_id, external_order_id="SIM-1003")
    engine.cancel_order(order3.order_id, reason="Operator / system cancelled before fill.")
    print_order_snapshot(engine._get_order(order3.order_id))

    # --------------------------------------------------------
    # CASE 4: RECONCILE MISMATCH
    # --------------------------------------------------------
    # Here we deliberately create local state that says the order
    # is ACKNOWLEDGED with zero fills. Then we reconcile against
    # an authoritative external view that says the order was
    # CANCELLED with zero fills.
    # --------------------------------------------------------
    print_separator("CASE 4 - RECONCILE LOCAL STATE TO EXTERNAL TRUTH")
    decision4 = build_demo_decision("reconcile_example", "strat_004", "risk_004")
    print_decision(decision4)

    order4 = engine.submit_order(decision4)
    engine.acknowledge_order(order4.order_id, external_order_id="SIM-1004")
    engine.reconcile_order(
        order4.order_id,
        external_status=OrderStatus.CANCELLED,
        external_filled_qty=0,
        note="External OMS reported cancellation after local event gap."
    )
    print_order_snapshot(engine._get_order(order4.order_id))

    print_separator("FINAL EVENT LOG")
    print_events(engine)


if __name__ == "__main__":
    main()