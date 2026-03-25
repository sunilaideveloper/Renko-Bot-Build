from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, asdict, field
from enum import Enum
from typing import Dict, List, Optional
from datetime import datetime
import uuid


# ============================================================
# MODULE 7 - LESSON 3
# BUILD THE EXECUTION INTERFACE
# ------------------------------------------------------------
# PURPOSE
# This teaching file shows how to put a CLEAN SHARED INTERFACE
# in front of execution so the rest of the bot does not depend
# directly on PaperSim internals or future broker internals.
#
# This file demonstrates:
# 1. A broker-agnostic execution contract
# 2. One PaperSim-style implementation
# 3. One broker-template implementation
# 4. One orchestration layer calling BOTH through the same API
#
# IMPORTANT
# The goal is NOT to build live routing here.
# The goal is to keep the action layer swappable without
# rewriting the whole bot.
# ============================================================


# ============================================================
# ENUMS
# ============================================================

class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"


class AdapterMode(str, Enum):
    PAPERSIM = "PAPERSIM"
    BROKER_TEMPLATE = "BROKER_TEMPLATE"


# ============================================================
# INPUT OBJECTS
# ------------------------------------------------------------
# These come INTO the execution layer from the upstream system.
# ============================================================

@dataclass
class ApprovedExecutionDecision:
    """
    Final approved decision handed into execution.

    The orchestration layer should not care which execution
    backend is used. It passes the same structured decision
    either way.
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


@dataclass
class MarketBar:
    """
    Minimal bar input used by the PaperSim implementation.

    The broker-template implementation will accept the same
    method call for interface compatibility, but may simply
    ignore it or log it in this lesson.
    """
    symbol: str
    bar_index: int
    timestamp: str
    open: float
    high: float
    low: float
    close: float


# ============================================================
# OUTPUT / SHARED OBJECTS
# ------------------------------------------------------------
# These are the shapes the rest of the bot should receive.
# ============================================================

@dataclass
class ExecutionSubmissionResult:
    """
    Standardized result returned when the orchestration layer
    submits an approved decision into execution.

    accepted:
        Whether the backend accepted the decision into its own
        action pipeline.

    backend_order_id:
        Backend-specific order identifier.

    message:
        Human-readable summary of what happened.
    """
    adapter_mode: AdapterMode
    accepted: bool
    backend_order_id: Optional[str]
    message: str


@dataclass
class ExecutionEvent:
    """
    Shared event shape emitted by all execution adapters.

    Even if the underlying engine is different, the event format
    exposed to the rest of the bot should remain usable.
    """
    event_id: str
    adapter_mode: AdapterMode
    timestamp: str
    event_type: str
    message: str
    backend_order_id: Optional[str] = None
    symbol: Optional[str] = None


@dataclass
class PositionSnapshot:
    """
    Shared position snapshot shape.

    In the PaperSim adapter this is a real simulated position.
    In the broker-template adapter it is a placeholder / empty
    state for this lesson.
    """
    symbol: str
    quantity: int
    average_price: float
    realized_pnl_money: float
    unrealized_pnl_money: float


@dataclass
class ExecutionStateSnapshot:
    """
    Unified execution-state snapshot shape.

    This is what the orchestration layer should consume rather
    than reaching into adapter internals.
    """
    adapter_mode: AdapterMode
    open_order_count: int
    position_snapshots: List[PositionSnapshot]
    event_count: int


# ============================================================
# SHARED EXECUTION INTERFACE
# ------------------------------------------------------------
# This is the core Lesson 3 contract.
#
# The rest of the bot should depend on THIS, not on a specific
# backend implementation.
# ============================================================

class ExecutionAdapter(ABC):
    """
    Shared execution interface.

    This is the broker-agnostic contract used by the rest
    of the bot.
    """

    @abstractmethod
    def submit_approved_decision(
        self,
        decision: ApprovedExecutionDecision,
        current_bar_index: int
    ) -> ExecutionSubmissionResult:
        """
        Accept an approved decision into the execution backend.
        """
        raise NotImplementedError

    @abstractmethod
    def process_bar(self, bar: MarketBar) -> None:
        """
        Process a bar update.

        In PaperSim this may drive fills and mark-to-market.
        In a broker adapter this may be ignored or used only
        for internal observability in this lesson.
        """
        raise NotImplementedError

    @abstractmethod
    def get_state_snapshot(self) -> ExecutionStateSnapshot:
        """
        Return a backend-agnostic execution state snapshot.
        """
        raise NotImplementedError

    @abstractmethod
    def get_events(self) -> List[ExecutionEvent]:
        """
        Return emitted execution events in shared format.
        """
        raise NotImplementedError


# ============================================================
# UTILITY HELPERS
# ============================================================

def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def side_to_signed_qty(side: OrderSide, quantity: int) -> int:
    return quantity if side == OrderSide.BUY else -quantity


# ============================================================
# PAPERSIM IMPLEMENTATION
# ------------------------------------------------------------
# This is a compact interface-compliant PaperSim adapter.
# It keeps the Lesson 2 spirit, but the point here is that it
# now sits BEHIND the shared contract.
# ============================================================

@dataclass
class _PaperOrder:
    order_id: str
    symbol: str
    side: OrderSide
    quantity: int
    submit_bar_index: int
    eligible_fill_bar_index: int
    status: str
    reference_price: float


@dataclass
class _PaperPosition:
    symbol: str
    quantity: int = 0
    average_price: float = 0.0
    realized_pnl_money: float = 0.0
    unrealized_pnl_money: float = 0.0
    last_mark_price: float = 0.0


class PaperSimExecutionAdapter(ExecutionAdapter):
    """
    Reference execution implementation.

    This adapter:
    - stores paper orders
    - fills market orders at the next bar open
    - updates simple position state
    - emits shared execution events
    """

    def __init__(self, point_values: Dict[str, float]) -> None:
        self.point_values = point_values
        self.orders: List[_PaperOrder] = []
        self.positions: Dict[str, _PaperPosition] = {}
        self.events: List[ExecutionEvent] = []

    def _emit(self, event_type: str, message: str, backend_order_id: Optional[str] = None, symbol: Optional[str] = None) -> None:
        self.events.append(
            ExecutionEvent(
                event_id=new_id("evt"),
                adapter_mode=AdapterMode.PAPERSIM,
                timestamp=now_iso(),
                event_type=event_type,
                message=message,
                backend_order_id=backend_order_id,
                symbol=symbol
            )
        )

    def submit_approved_decision(
        self,
        decision: ApprovedExecutionDecision,
        current_bar_index: int
    ) -> ExecutionSubmissionResult:
        order = _PaperOrder(
            order_id=new_id("psim_ord"),
            symbol=decision.symbol,
            side=decision.side,
            quantity=decision.quantity,
            submit_bar_index=current_bar_index,
            eligible_fill_bar_index=current_bar_index + 1,
            status="SUBMITTED",
            reference_price=decision.reference_price
        )
        self.orders.append(order)

        self._emit(
            event_type="ORDER_SUBMITTED",
            backend_order_id=order.order_id,
            symbol=order.symbol,
            message=(
                f"PaperSim accepted order for {order.symbol} "
                f"{order.side.value} {order.quantity}. "
                f"Eligible on bar {order.eligible_fill_bar_index}."
            )
        )

        return ExecutionSubmissionResult(
            adapter_mode=AdapterMode.PAPERSIM,
            accepted=True,
            backend_order_id=order.order_id,
            message=f"Decision accepted into PaperSim as order {order.order_id}."
        )

    def process_bar(self, bar: MarketBar) -> None:
        # Fill eligible submitted orders at next bar open
        for order in self.orders:
            if order.status != "SUBMITTED":
                continue
            if order.symbol != bar.symbol:
                continue
            if order.eligible_fill_bar_index != bar.bar_index:
                continue

            order.status = "FILLED"
            self._apply_fill(order.symbol, order.side, order.quantity, bar.open)

            self._emit(
                event_type="ORDER_FILLED",
                backend_order_id=order.order_id,
                symbol=order.symbol,
                message=(
                    f"PaperSim filled order {order.order_id} at {bar.open:.2f} "
                    f"on bar {bar.bar_index}."
                )
            )

        # Mark position to latest close
        if bar.symbol in self.positions:
            pos = self.positions[bar.symbol]
            pos.last_mark_price = bar.close
            if pos.quantity > 0:
                points = bar.close - pos.average_price
            elif pos.quantity < 0:
                points = pos.average_price - bar.close
            else:
                points = 0.0

            pos.unrealized_pnl_money = points * abs(pos.quantity) * self.point_values[bar.symbol]

            self._emit(
                event_type="MARK_TO_MARKET",
                symbol=bar.symbol,
                message=(
                    f"PaperSim marked {bar.symbol} to {bar.close:.2f}. "
                    f"Unrealized P&L = ${pos.unrealized_pnl_money:.2f}."
                )
            )

    def _apply_fill(self, symbol: str, side: OrderSide, quantity: int, fill_price: float) -> None:
        signed_qty = side_to_signed_qty(side, quantity)
        point_value = self.point_values[symbol]

        if symbol not in self.positions:
            self.positions[symbol] = _PaperPosition(symbol=symbol)

        pos = self.positions[symbol]

        # Open from flat
        if pos.quantity == 0:
            pos.quantity = signed_qty
            pos.average_price = fill_price
            pos.last_mark_price = fill_price
            pos.unrealized_pnl_money = 0.0

            self._emit(
                event_type="POSITION_UPDATED",
                symbol=symbol,
                message=(
                    f"PaperSim opened {symbol} position. "
                    f"Quantity = {pos.quantity}, average price = {pos.average_price:.2f}."
                )
            )
            return

        # Add same direction
        if pos.quantity * signed_qty > 0:
            new_qty = pos.quantity + signed_qty
            weighted_cost = abs(pos.quantity) * pos.average_price + abs(signed_qty) * fill_price
            pos.quantity = new_qty
            pos.average_price = weighted_cost / abs(new_qty)
            pos.last_mark_price = fill_price

            self._emit(
                event_type="POSITION_UPDATED",
                symbol=symbol,
                message=(
                    f"PaperSim increased {symbol} position. "
                    f"Quantity = {pos.quantity}, average price = {pos.average_price:.2f}."
                )
            )
            return

        # Reduce / close / flip
        closing_qty = min(abs(pos.quantity), abs(signed_qty))

        if pos.quantity > 0:
            realized_points = fill_price - pos.average_price
        else:
            realized_points = pos.average_price - fill_price

        realized_money = realized_points * closing_qty * point_value
        pos.realized_pnl_money += realized_money
        remaining_qty = pos.quantity + signed_qty

        if remaining_qty == 0:
            pos.quantity = 0
            pos.average_price = 0.0
            pos.unrealized_pnl_money = 0.0
            pos.last_mark_price = fill_price

            self._emit(
                event_type="POSITION_UPDATED",
                symbol=symbol,
                message=(
                    f"PaperSim closed {symbol} position. "
                    f"Realized P&L added = ${realized_money:.2f}."
                )
            )
            return

        if pos.quantity * remaining_qty > 0:
            pos.quantity = remaining_qty
            pos.last_mark_price = fill_price

            self._emit(
                event_type="POSITION_UPDATED",
                symbol=symbol,
                message=(
                    f"PaperSim reduced {symbol} position. "
                    f"Remaining quantity = {pos.quantity}. "
                    f"Realized P&L added = ${realized_money:.2f}."
                )
            )
            return

        # Flip
        pos.quantity = remaining_qty
        pos.average_price = fill_price
        pos.last_mark_price = fill_price
        pos.unrealized_pnl_money = 0.0

        self._emit(
            event_type="POSITION_UPDATED",
            symbol=symbol,
            message=(
                f"PaperSim flipped {symbol} position. "
                f"New quantity = {pos.quantity}, new average price = {pos.average_price:.2f}. "
                f"Realized P&L added = ${realized_money:.2f}."
            )
        )

    def get_state_snapshot(self) -> ExecutionStateSnapshot:
        positions = [
            PositionSnapshot(
                symbol=pos.symbol,
                quantity=pos.quantity,
                average_price=pos.average_price,
                realized_pnl_money=pos.realized_pnl_money,
                unrealized_pnl_money=pos.unrealized_pnl_money
            )
            for pos in self.positions.values()
        ]

        open_order_count = sum(1 for order in self.orders if order.status == "SUBMITTED")

        return ExecutionStateSnapshot(
            adapter_mode=AdapterMode.PAPERSIM,
            open_order_count=open_order_count,
            position_snapshots=positions,
            event_count=len(self.events)
        )

    def get_events(self) -> List[ExecutionEvent]:
        return list(self.events)


# ============================================================
# BROKER TEMPLATE IMPLEMENTATION
# ------------------------------------------------------------
# This is NOT a live broker client.
# It is a template adapter proving that the same interface can
# be implemented by a different backend without changing the
# caller contract.
# ============================================================

class BrokerTemplateExecutionAdapter(ExecutionAdapter):
    """
    Broker-agnostic template adapter.

    For Lesson 3 this adapter only:
    - accepts approved decisions into a template order queue
    - emits standardized events
    - returns shared snapshots

    It does not perform real network routing.
    """

    def __init__(self) -> None:
        self.template_orders: List[dict] = []
        self.events: List[ExecutionEvent] = []

    def _emit(self, event_type: str, message: str, backend_order_id: Optional[str] = None, symbol: Optional[str] = None) -> None:
        self.events.append(
            ExecutionEvent(
                event_id=new_id("evt"),
                adapter_mode=AdapterMode.BROKER_TEMPLATE,
                timestamp=now_iso(),
                event_type=event_type,
                message=message,
                backend_order_id=backend_order_id,
                symbol=symbol
            )
        )

    def submit_approved_decision(
        self,
        decision: ApprovedExecutionDecision,
        current_bar_index: int
    ) -> ExecutionSubmissionResult:
        broker_order_id = new_id("broker_ord")

        self.template_orders.append(
            {
                "broker_order_id": broker_order_id,
                "symbol": decision.symbol,
                "side": decision.side.value,
                "quantity": decision.quantity,
                "order_type": decision.order_type.value,
                "submit_bar_index": current_bar_index,
                "status": "STAGED_FOR_ROUTING",
                "setup_name": decision.setup_name,
                "strategy_decision_id": decision.strategy_decision_id,
                "risk_decision_id": decision.risk_decision_id,
            }
        )

        self._emit(
            event_type="ORDER_STAGED",
            backend_order_id=broker_order_id,
            symbol=decision.symbol,
            message=(
                f"Broker template staged order for {decision.symbol} "
                f"{decision.side.value} {decision.quantity}."
            )
        )

        return ExecutionSubmissionResult(
            adapter_mode=AdapterMode.BROKER_TEMPLATE,
            accepted=True,
            backend_order_id=broker_order_id,
            message=f"Decision accepted into broker template as staged order {broker_order_id}."
        )

    def process_bar(self, bar: MarketBar) -> None:
        """
        Bar processing is not used by this adapter in Lesson 3,
        but the method exists to satisfy the shared interface.
        """
        self._emit(
            event_type="BAR_IGNORED",
            symbol=bar.symbol,
            message=(
                f"Broker template received bar {bar.bar_index} for {bar.symbol}, "
                f"but does not use bar-based fill logic in Lesson 3."
            )
        )

    def get_state_snapshot(self) -> ExecutionStateSnapshot:
        return ExecutionStateSnapshot(
            adapter_mode=AdapterMode.BROKER_TEMPLATE,
            open_order_count=len(self.template_orders),
            position_snapshots=[],
            event_count=len(self.events)
        )

    def get_events(self) -> List[ExecutionEvent]:
        return list(self.events)


# ============================================================
# ORCHESTRATION LAYER
# ------------------------------------------------------------
# This is the teaching payoff of Lesson 3.
#
# The orchestration layer depends on the shared interface only.
# It does NOT care which adapter implementation sits behind it.
# ============================================================

class ExecutionOrchestrator:
    """
    Thin orchestration layer that consumes the shared interface.

    This class is intentionally boring.
    That is the point.

    It proves that the caller logic does not need rewriting when
    the adapter changes.
    """

    def __init__(self, adapter: ExecutionAdapter) -> None:
        self.adapter = adapter

    def handle_approved_decision(
        self,
        decision: ApprovedExecutionDecision,
        current_bar_index: int
    ) -> ExecutionSubmissionResult:
        """
        Send the approved decision through the execution contract.
        """
        return self.adapter.submit_approved_decision(
            decision=decision,
            current_bar_index=current_bar_index
        )

    def on_bar(self, bar: MarketBar) -> None:
        """
        Forward bar updates through the same shared contract.
        """
        self.adapter.process_bar(bar)

    def get_state_snapshot(self) -> ExecutionStateSnapshot:
        return self.adapter.get_state_snapshot()

    def get_events(self) -> List[ExecutionEvent]:
        return self.adapter.get_events()


# ============================================================
# DISPLAY HELPERS
# ============================================================

def print_separator(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_submission_result(result: ExecutionSubmissionResult) -> None:
    print("SUBMISSION RESULT")
    for key, value in asdict(result).items():
        print(f"{key}: {value}")


def print_state_snapshot(snapshot: ExecutionStateSnapshot) -> None:
    print("\nSTATE SNAPSHOT")
    print(f"adapter_mode: {snapshot.adapter_mode.value}")
    print(f"open_order_count: {snapshot.open_order_count}")
    print(f"event_count: {snapshot.event_count}")
    print("position_snapshots:")
    if snapshot.position_snapshots:
        for pos in snapshot.position_snapshots:
            print(f"  - {asdict(pos)}")
    else:
        print("  - []")


def print_events(events: List[ExecutionEvent]) -> None:
    print("\nEVENTS")
    if events:
        for event in events:
            print(asdict(event))
    else:
        print("[]")


# ============================================================
# DEMO DATA
# ============================================================

def build_demo_decision() -> ApprovedExecutionDecision:
    return ApprovedExecutionDecision(
        symbol="MES",
        side=OrderSide.BUY,
        quantity=2,
        order_type=OrderType.MARKET,
        reference_price=5100.00,
        setup_name="renko_pullback_continuation",
        strategy_decision_id="strat_dec_1001",
        risk_decision_id="risk_dec_1001",
        risk_summary="APPROVED: final size 2, execution allowed."
    )


def build_demo_bar(bar_index: int, open_price: float, close_price: float) -> MarketBar:
    return MarketBar(
        symbol="MES",
        bar_index=bar_index,
        timestamp=f"2026-03-24T14:{30 + bar_index:02d}:00Z",
        open=open_price,
        high=max(open_price, close_price) + 0.5,
        low=min(open_price, close_price) - 0.5,
        close=close_price
    )


# ============================================================
# MAIN DEMO
# ------------------------------------------------------------
# We run the SAME orchestration flow twice:
# 1. against the PaperSim adapter
# 2. against the BrokerTemplate adapter
#
# This proves swappability without changing caller logic.
# ============================================================

def run_demo(adapter_name: str, adapter: ExecutionAdapter) -> None:
    orchestrator = ExecutionOrchestrator(adapter=adapter)
    decision = build_demo_decision()

    print_separator(f"{adapter_name} - STEP 1: SUBMIT APPROVED DECISION")
    result = orchestrator.handle_approved_decision(decision=decision, current_bar_index=0)
    print_submission_result(result)
    print_state_snapshot(orchestrator.get_state_snapshot())
    print_events(orchestrator.get_events())

    print_separator(f"{adapter_name} - STEP 2: PROCESS NEXT BAR")
    bar = build_demo_bar(bar_index=1, open_price=5101.00, close_price=5102.50)
    orchestrator.on_bar(bar)
    print_state_snapshot(orchestrator.get_state_snapshot())
    print_events(orchestrator.get_events())


def main() -> None:
    # --------------------------------------------------------
    # Demo 1: PaperSim implementation
    # --------------------------------------------------------
    papersim_adapter = PaperSimExecutionAdapter(point_values={"MES": 5.0})
    run_demo("PAPERSIM ADAPTER", papersim_adapter)

    # --------------------------------------------------------
    # Demo 2: Broker-template implementation
    # --------------------------------------------------------
    broker_template_adapter = BrokerTemplateExecutionAdapter()
    run_demo("BROKER TEMPLATE ADAPTER", broker_template_adapter)


if __name__ == "__main__":
    main()