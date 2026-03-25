# execution_extensions_lesson6.py

"""
MODULE 7 - LESSON 6
Add Optional Messaging and Broker Adapters

WHAT THIS FILE DOES
-------------------
This file shows how to add OPTIONAL messaging and OPTIONAL broker-adapter structure
to the execution layer without turning the reference build into a live-routing mess.

WHY THIS FILE EXISTS
--------------------
By Lesson 6, the execution core should already exist.
The student should already have:
- an execution path
- lifecycle state
- safety controls
- PaperSim as the reference route

This lesson does NOT replace that foundation.
It extends it in a controlled way.

WHAT THIS FILE BUILDS
---------------------
1) A notification router
2) Three notifier channels:
   - Dashboard
   - Email
   - SMS
3) A shared broker adapter contract
4) A Paper broker adapter (reference-safe path)
5) A template broker adapter (future extension path)
6) An execution engine that:
   - emits execution events
   - routes optional notifications
   - can route through different adapters
   - refuses to pretend a template adapter is the same as production live routing

ARCHITECTURE POSITION
---------------------
Strategy proposes
-> Risk approves
-> Execution checks safety
-> Execution creates an order
-> Optional broker adapter translates/routs that order
-> Optional notifier layer makes events visible

CRITICAL COURSE DECISION
------------------------
The reference build remains PaperSim first.

Broker adapters and messaging belong in the optional extension lane.
This file reinforces that by supporting:
- Paper routing
- dry-run broker translation
- explicit refusal when live routing is not implemented

WHAT PROBLEM THIS PREVENTS
--------------------------
Without this structure, students often do one of two bad things:

1) They weld email/SMS/dashboard code directly into execution logic,
   which makes the action layer tangled and ugly.

2) They hard-wire one broker API into the core build too early,
   which makes the system fragile and hard to test.

This file prevents both mistakes.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional
import uuid


# =============================================================================
# ENUMS
# =============================================================================
# These enums keep the execution extension layer explicit.
# Clear labels are better than random strings scattered around the code.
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


class NotificationChannel(str, Enum):
    DASHBOARD = "DASHBOARD"
    EMAIL = "EMAIL"
    SMS = "SMS"


class MessageSeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


# =============================================================================
# CORE EXECUTION DATA OBJECTS
# =============================================================================
# These are the main inputs and outputs used by the lesson.
# =============================================================================

@dataclass
class ApprovedDecision:
    """
    This object represents a trade decision that has already passed
    the strategy and risk layers.

    Execution does NOT decide whether the trade idea is good here.
    Execution only decides whether it can safely act on it and how
    that action should be routed.
    """
    decision_id: str
    symbol: str
    side: Side
    quantity: int
    intended_price: float
    stop_price: Optional[float]
    rationale: str


@dataclass
class SafetyState:
    """
    This is a deliberately simple safety object.

    Lesson 5 already covered deeper safety and circuit breaker logic.
    For Lesson 6 we only need enough safety state to show that:
    - messaging can escalate blocked conditions
    - adapters should not bypass execution safety
    """
    mode: ExecutionSafetyMode = ExecutionSafetyMode.RUNNING
    block_reason: Optional[str] = None


@dataclass
class PaperOrder:
    """
    This is the execution-layer order object.

    It is still the internal order model.
    A broker adapter may translate it later, but the internal model
    belongs to the bot, not to any broker.
    """
    order_id: str
    decision_id: str
    symbol: str
    side: Side
    quantity: int
    intended_price: float
    created_at: datetime
    status: OrderStatus = OrderStatus.SUBMITTED
    broker_order_id: Optional[str] = None


@dataclass
class ExecutionEvent:
    """
    Every meaningful execution action should become an event.

    Why?
    Because events are the clean handoff point into:
    - logs
    - dashboards
    - email
    - SMS
    - later monitoring workflows
    """
    timestamp: datetime
    event_type: str
    message: str
    severity: MessageSeverity
    symbol: Optional[str] = None
    order_id: Optional[str] = None
    decision_id: Optional[str] = None
    details: Dict[str, object] = field(default_factory=dict)


@dataclass
class NotificationMessage:
    """
    This is the notification object sent into a notifier channel.

    It is separate from the event because:
    - one event may fan out into several channels
    - each channel may need its own delivery metadata
    """
    message_id: str
    channel: NotificationChannel
    subject: str
    body: str
    severity: MessageSeverity
    created_at: datetime
    recipient: Optional[str] = None
    delivery_status: str = "QUEUED"


@dataclass
class BrokerOrderPayload:
    """
    This object represents the BROKER-SHAPED order payload.

    This is important:
    The internal PaperOrder and the broker payload are not the same thing.

    The adapter's job is to translate between them.
    """
    client_order_id: str
    symbol: str
    side: str
    quantity: int
    order_type: str
    limit_price: Optional[float]
    notes: str


@dataclass
class BrokerRouteResult:
    """
    This is what comes back from an adapter route attempt.

    It tells the execution layer:
    - whether the adapter accepted the route request
    - what route status occurred
    - which adapter handled it
    - what broker id exists, if any
    - what payload was used
    """
    accepted: bool
    route_status: str
    adapter_name: str
    broker_order_id: Optional[str]
    message: str
    payload: Dict[str, object]


@dataclass
class ExecutionResponse:
    """
    This is the object returned to the caller after the execution layer
    tries to route an approved decision.

    It provides both:
    - human-readable meaning
    - machine-readable fields for later processing
    """
    accepted: bool
    execution_state: str
    route_status: str
    order_id: Optional[str]
    broker_order_id: Optional[str]
    adapter_name: str
    message: str
    block_reason: Optional[str]
    routed_payload: Optional[Dict[str, object]]


# =============================================================================
# NOTIFIER CHANNELS
# =============================================================================
# Messaging should sit OUTSIDE the execution core.
# These classes simulate delivery to the three lesson channels:
# dashboard, email, and SMS.
# =============================================================================

class BaseNotifier(ABC):
    def __init__(self, channel: NotificationChannel, default_recipient: Optional[str] = None) -> None:
        self.channel = channel
        self.default_recipient = default_recipient
        self.sent_messages: List[NotificationMessage] = []

    def send(self, message: NotificationMessage) -> NotificationMessage:
        """
        Deliver a notification in this lesson's simplified demo world.

        In a real system:
        - dashboard would push into UI state / event store
        - email would call a mail provider
        - SMS would call a messaging provider

        Here we simply mark the message as delivered and store it.
        """
        if message.recipient is None:
            message.recipient = self.default_recipient

        message.delivery_status = "DELIVERED"
        self.sent_messages.append(message)
        return message


class DashboardNotifier(BaseNotifier):
    def __init__(self) -> None:
        super().__init__(channel=NotificationChannel.DASHBOARD, default_recipient="dashboard")


class EmailNotifier(BaseNotifier):
    def __init__(self, default_recipient: str = "ops@example.com") -> None:
        super().__init__(channel=NotificationChannel.EMAIL, default_recipient=default_recipient)


class SMSNotifier(BaseNotifier):
    def __init__(self, default_recipient: str = "+447700900123") -> None:
        super().__init__(channel=NotificationChannel.SMS, default_recipient=default_recipient)


# =============================================================================
# NOTIFICATION ROUTER
# =============================================================================
# This class decides which events go to which channels.
# That matters because not every event deserves SMS or email.
# =============================================================================

class NotificationRouter:
    def __init__(
        self,
        notifiers: List[BaseNotifier],
        routing_rules: Optional[Dict[str, List[NotificationChannel]]] = None
    ) -> None:
        self.notifiers = {notifier.channel: notifier for notifier in notifiers}
        self.routing_rules = routing_rules or {}

    def notify_event(self, event: ExecutionEvent) -> List[NotificationMessage]:
        """
        Fan one execution event out into one or more messaging channels.

        This prevents the execution engine from needing to know HOW
        each message is delivered.
        """
        channels = self.routing_rules.get(event.event_type, [NotificationChannel.DASHBOARD])
        delivered_messages: List[NotificationMessage] = []

        for channel in channels:
            notifier = self.notifiers.get(channel)
            if notifier is None:
                continue

            message = NotificationMessage(
                message_id=str(uuid.uuid4())[:8],
                channel=channel,
                subject=f"{event.event_type} | {event.severity.value}",
                body=f"{event.message} | details={event.details}",
                severity=event.severity,
                created_at=event.timestamp
            )
            delivered_messages.append(notifier.send(message))

        return delivered_messages

    def snapshot(self) -> Dict[str, List[Dict[str, object]]]:
        """
        Return all delivered notifications grouped by channel.

        This is useful for:
        - demo output
        - testing
        - future dashboard inspection
        """
        data: Dict[str, List[Dict[str, object]]] = {}
        for channel, notifier in self.notifiers.items():
            data[channel.value] = [asdict(message) for message in notifier.sent_messages]
        return data


# =============================================================================
# BROKER ADAPTER CONTRACT
# =============================================================================
# The execution core should depend on this interface, not on one broker.
# =============================================================================

class BrokerAdapter(ABC):
    adapter_name: str

    @abstractmethod
    def translate_order(self, order: PaperOrder) -> BrokerOrderPayload:
        """
        Convert the bot's internal PaperOrder into a broker-shaped payload.
        """
        raise NotImplementedError

    @abstractmethod
    def submit_order(self, order: PaperOrder) -> BrokerRouteResult:
        """
        Route or simulate the routing of an order.
        """
        raise NotImplementedError


# =============================================================================
# REFERENCE ADAPTER: PAPER
# =============================================================================
# This is the safe reference path.
# It does not place live orders.
# It lets the execution engine behave like a proper machine without
# exposing students to broker/API complexity too early.
# =============================================================================

class PaperBrokerAdapter(BrokerAdapter):
    adapter_name = "PaperBrokerAdapter"

    def translate_order(self, order: PaperOrder) -> BrokerOrderPayload:
        return BrokerOrderPayload(
            client_order_id=order.order_id,
            symbol=order.symbol,
            side=order.side.value,
            quantity=order.quantity,
            order_type="PAPER_MARKET",
            limit_price=None,
            notes="Reference execution path. No live broker call is made."
        )

    def submit_order(self, order: PaperOrder) -> BrokerRouteResult:
        payload = self.translate_order(order)

        return BrokerRouteResult(
            accepted=True,
            route_status="PAPER_FILLED",
            adapter_name=self.adapter_name,
            broker_order_id=f"PAPER-{order.order_id}",
            message="Paper adapter accepted and filled the order in simulation.",
            payload=asdict(payload)
        )


# =============================================================================
# TEMPLATE ADAPTER: FUTURE EXTENSION
# =============================================================================
# This class demonstrates the FUTURE shape of a live broker adapter without
# pretending that a real API integration is already done.
#
# dry_run=True:
#     translate and acknowledge the route request, but do not send anything live
#
# dry_run=False:
#     explicitly refuse because the live implementation is not part of the
#     reference build in this lesson
# =============================================================================

class BrokerAdapterTemplate(BrokerAdapter):
    def __init__(self, adapter_name: str = "BrokerAdapterTemplate", dry_run: bool = True) -> None:
        self.adapter_name = adapter_name
        self.dry_run = dry_run

    def translate_order(self, order: PaperOrder) -> BrokerOrderPayload:
        return BrokerOrderPayload(
            client_order_id=order.order_id,
            symbol=order.symbol,
            side=order.side.value,
            quantity=order.quantity,
            order_type="LIMIT",
            limit_price=order.intended_price,
            notes="Template payload for future live routing work."
        )

    def submit_order(self, order: PaperOrder) -> BrokerRouteResult:
        payload = self.translate_order(order)

        # DRY RUN is the safe extension step:
        # students can inspect the payload without pretending the bot is live-ready.
        if self.dry_run:
            return BrokerRouteResult(
                accepted=True,
                route_status="DRY_RUN_ONLY",
                adapter_name=self.adapter_name,
                broker_order_id=f"DRYRUN-{order.order_id}",
                message="Adapter translated the order but intentionally did not send a live broker request.",
                payload=asdict(payload)
            )

        # If the student turns dry_run off without building a real integration,
        # the adapter should stop explicitly rather than silently pretending.
        return BrokerRouteResult(
            accepted=False,
            route_status="NOT_IMPLEMENTED",
            adapter_name=self.adapter_name,
            broker_order_id=None,
            message="Template adapter intentionally stops here. Real live routing is not part of the reference build.",
            payload=asdict(payload)
        )


# =============================================================================
# EXECUTION ENGINE WITH OPTIONAL EXTENSIONS
# =============================================================================
# This is the lesson's main object.
#
# It keeps the execution core separate from:
# - notifier implementation details
# - broker-specific routing details
#
# That is the entire architectural point of the lesson.
# =============================================================================

class ExecutionEngineWithExtensions:
    def __init__(
        self,
        broker_adapter: BrokerAdapter,
        notification_router: Optional[NotificationRouter] = None
    ) -> None:
        self.broker_adapter = broker_adapter
        self.notification_router = notification_router
        self.safety_state = SafetyState()

        # Internal stores kept simple for teaching clarity.
        self.orders: Dict[str, PaperOrder] = {}
        self.events: List[ExecutionEvent] = []

    def set_safety_state(self, mode: ExecutionSafetyMode, block_reason: Optional[str] = None) -> None:
        """
        Update the current execution safety state.

        We keep this small here because deep safety logic belongs to Lesson 5.
        The point in Lesson 6 is to show that messaging and adapters respect
        the execution safety gate rather than bypass it.
        """
        self.safety_state = SafetyState(mode=mode, block_reason=block_reason)

        self._emit_event(
            event_type="SAFETY_STATE_CHANGED",
            message="Execution safety state updated.",
            severity=MessageSeverity.WARNING if mode != ExecutionSafetyMode.RUNNING else MessageSeverity.INFO,
            details={
                "safety_mode": mode.value,
                "block_reason": block_reason
            }
        )

    def _emit_event(
        self,
        event_type: str,
        message: str,
        severity: MessageSeverity,
        symbol: Optional[str] = None,
        order_id: Optional[str] = None,
        decision_id: Optional[str] = None,
        details: Optional[Dict[str, object]] = None
    ) -> None:
        """
        Create an execution event and optionally fan it into messaging channels.
        """
        event = ExecutionEvent(
            timestamp=datetime.now(timezone.utc),
            event_type=event_type,
            message=message,
            severity=severity,
            symbol=symbol,
            order_id=order_id,
            decision_id=decision_id,
            details=details or {}
        )
        self.events.append(event)

        if self.notification_router is not None:
            self.notification_router.notify_event(event)

    def submit_approved_decision(self, decision: ApprovedDecision) -> ExecutionResponse:
        """
        Main execution entry point.

        FLOW
        ----
        1) Respect execution safety first
        2) Create internal order
        3) Emit submission event
        4) Hand order to the adapter
        5) Interpret adapter result
        6) Emit messaging events
        7) Return a structured execution response
        """

        # ---------------------------------------------------------------------
        # STEP 1: SAFETY FIRST
        # ---------------------------------------------------------------------
        # Even optional adapters and optional messaging must respect the execution
        # safety gate. Nothing routes if execution is not allowed to act.
        # ---------------------------------------------------------------------
        if self.safety_state.mode != ExecutionSafetyMode.RUNNING:
            block_reason = self.safety_state.block_reason or self.safety_state.mode.value

            self._emit_event(
                event_type="EXECUTION_BLOCKED",
                message=f"Approved decision blocked by execution safety: {block_reason}",
                severity=MessageSeverity.CRITICAL,
                symbol=decision.symbol,
                decision_id=decision.decision_id,
                details={
                    "safety_mode": self.safety_state.mode.value,
                    "block_reason": block_reason
                }
            )

            return ExecutionResponse(
                accepted=False,
                execution_state="BLOCKED",
                route_status="BLOCKED_BY_SAFETY",
                order_id=None,
                broker_order_id=None,
                adapter_name=self.broker_adapter.adapter_name,
                message=f"Execution blocked before routing: {block_reason}",
                block_reason=block_reason,
                routed_payload=None
            )

        # ---------------------------------------------------------------------
        # STEP 2: CREATE INTERNAL ORDER
        # ---------------------------------------------------------------------
        # The execution engine creates the internal order first.
        # This prevents broker-specific data models from swallowing the bot's
        # internal execution language.
        # ---------------------------------------------------------------------
        order = PaperOrder(
            order_id=str(uuid.uuid4())[:8],
            decision_id=decision.decision_id,
            symbol=decision.symbol,
            side=decision.side,
            quantity=decision.quantity,
            intended_price=decision.intended_price,
            created_at=datetime.now(timezone.utc)
        )
        self.orders[order.order_id] = order

        self._emit_event(
            event_type="ORDER_SUBMITTED",
            message="Approved decision converted into an execution order.",
            severity=MessageSeverity.INFO,
            symbol=order.symbol,
            order_id=order.order_id,
            decision_id=order.decision_id,
            details={
                "side": order.side.value,
                "quantity": order.quantity,
                "intended_price": order.intended_price,
                "adapter_name": self.broker_adapter.adapter_name
            }
        )

        # ---------------------------------------------------------------------
        # STEP 3: ROUTE THROUGH THE ACTIVE ADAPTER
        # ---------------------------------------------------------------------
        # This is where the execution engine hands off to:
        # - PaperBrokerAdapter
        # - BrokerAdapterTemplate
        # - later, a real broker adapter if the student builds one
        # ---------------------------------------------------------------------
        route_result = self.broker_adapter.submit_order(order)
        order.broker_order_id = route_result.broker_order_id

        # ---------------------------------------------------------------------
        # STEP 4A: REFERENCE PAPER PATH
        # ---------------------------------------------------------------------
        if route_result.route_status == "PAPER_FILLED":
            order.status = OrderStatus.ACKNOWLEDGED
            self._emit_event(
                event_type="ORDER_ACKNOWLEDGED",
                message="Order acknowledged by the paper adapter.",
                severity=MessageSeverity.INFO,
                symbol=order.symbol,
                order_id=order.order_id,
                decision_id=order.decision_id,
                details={"broker_order_id": order.broker_order_id}
            )

            order.status = OrderStatus.FILLED
            self._emit_event(
                event_type="ORDER_FILLED",
                message="Paper order filled in the reference path.",
                severity=MessageSeverity.INFO,
                symbol=order.symbol,
                order_id=order.order_id,
                decision_id=order.decision_id,
                details={
                    "fill_price": order.intended_price,
                    "broker_order_id": order.broker_order_id
                }
            )

            return ExecutionResponse(
                accepted=True,
                execution_state=order.status.value,
                route_status=route_result.route_status,
                order_id=order.order_id,
                broker_order_id=order.broker_order_id,
                adapter_name=route_result.adapter_name,
                message=route_result.message,
                block_reason=None,
                routed_payload=route_result.payload
            )

        # ---------------------------------------------------------------------
        # STEP 4B: SAFE EXTENSION PATH - DRY RUN
        # ---------------------------------------------------------------------
        # This is the correct next extension step after PaperSim:
        # translate and inspect the broker payload without claiming the bot is
        # ready for real capital.
        # ---------------------------------------------------------------------
        if route_result.route_status == "DRY_RUN_ONLY":
            order.status = OrderStatus.ACKNOWLEDGED

            self._emit_event(
                event_type="BROKER_DRY_RUN",
                message="Order translated for broker routing but kept in dry-run mode.",
                severity=MessageSeverity.WARNING,
                symbol=order.symbol,
                order_id=order.order_id,
                decision_id=order.decision_id,
                details={
                    "broker_order_id": order.broker_order_id,
                    "payload": route_result.payload
                }
            )

            return ExecutionResponse(
                accepted=True,
                execution_state=order.status.value,
                route_status=route_result.route_status,
                order_id=order.order_id,
                broker_order_id=order.broker_order_id,
                adapter_name=route_result.adapter_name,
                message=route_result.message,
                block_reason=None,
                routed_payload=route_result.payload
            )

        # ---------------------------------------------------------------------
        # STEP 4C: TEMPLATE REFUSAL / NOT IMPLEMENTED
        # ---------------------------------------------------------------------
        # This is deliberate. A template adapter should stop honestly if the
        # student has not implemented real live routing.
        # ---------------------------------------------------------------------
        order.status = OrderStatus.REJECTED

        self._emit_event(
            event_type="ORDER_REJECTED",
            message="Adapter rejected or refused the order.",
            severity=MessageSeverity.WARNING,
            symbol=order.symbol,
            order_id=order.order_id,
            decision_id=order.decision_id,
            details={
                "route_status": route_result.route_status,
                "payload": route_result.payload
            }
        )

        return ExecutionResponse(
            accepted=False,
            execution_state=order.status.value,
            route_status=route_result.route_status,
            order_id=order.order_id,
            broker_order_id=order.broker_order_id,
            adapter_name=route_result.adapter_name,
            message=route_result.message,
            block_reason=route_result.route_status,
            routed_payload=route_result.payload
        )

    def get_order_snapshot(self) -> List[Dict[str, object]]:
        """
        Return current internal order state.
        """
        return [
            {
                "order_id": order.order_id,
                "decision_id": order.decision_id,
                "symbol": order.symbol,
                "side": order.side.value,
                "quantity": order.quantity,
                "intended_price": order.intended_price,
                "status": order.status.value,
                "broker_order_id": order.broker_order_id,
                "created_at": order.created_at.isoformat()
            }
            for order in self.orders.values()
        ]

    def get_event_snapshot(self) -> List[Dict[str, object]]:
        """
        Return execution events for log / dashboard / debugging inspection.
        """
        return [
            {
                "timestamp": event.timestamp.isoformat(),
                "event_type": event.event_type,
                "message": event.message,
                "severity": event.severity.value,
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

def make_decision(
    symbol: str,
    side: Side,
    quantity: int,
    intended_price: float,
    stop_price: Optional[float],
    rationale: str
) -> ApprovedDecision:
    """
    Simple helper so the demo cases stay readable.
    """
    return ApprovedDecision(
        decision_id=str(uuid.uuid4())[:8],
        symbol=symbol,
        side=side,
        quantity=quantity,
        intended_price=intended_price,
        stop_price=stop_price,
        rationale=rationale
    )


def print_response(label: str, response: ExecutionResponse) -> None:
    """
    Print one clean execution response block.
    """
    print("\n" + "=" * 100)
    print(label)
    print("=" * 100)
    print(f"accepted         : {response.accepted}")
    print(f"execution_state  : {response.execution_state}")
    print(f"route_status     : {response.route_status}")
    print(f"order_id         : {response.order_id}")
    print(f"broker_order_id  : {response.broker_order_id}")
    print(f"adapter_name     : {response.adapter_name}")
    print(f"message          : {response.message}")
    print(f"block_reason     : {response.block_reason}")
    print(f"routed_payload   : {response.routed_payload}")


def print_section(title: str, rows: List[Dict[str, object]]) -> None:
    """
    Print any list of dicts in a clean section.
    """
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)
    for row in rows:
        print(row)


# =============================================================================
# DEMO SCRIPT
# =============================================================================
# This demo intentionally covers the four lesson cases:
# 1) Paper + dashboard alerts
# 2) Safety block + escalated notifications
# 3) Broker dry-run payload translation
# 4) Template adapter refusing live routing
# =============================================================================

def run_demo() -> None:
    # -------------------------------------------------------------------------
    # BUILD THE NOTIFICATION STACK
    # -------------------------------------------------------------------------
    # Dashboard = routine operational visibility
    # Email     = higher-friction escalation / review
    # SMS       = urgent interruption path
    # -------------------------------------------------------------------------
    dashboard = DashboardNotifier()
    email = EmailNotifier(default_recipient="ops@renkobotbuild.local")
    sms = SMSNotifier(default_recipient="+447700900999")

    # These rules decide which channels receive which event types.
    routing_rules = {
        "ORDER_SUBMITTED": [NotificationChannel.DASHBOARD],
        "ORDER_FILLED": [NotificationChannel.DASHBOARD],
        "EXECUTION_BLOCKED": [NotificationChannel.DASHBOARD, NotificationChannel.EMAIL, NotificationChannel.SMS],
        "BROKER_DRY_RUN": [NotificationChannel.DASHBOARD, NotificationChannel.EMAIL],
        "ORDER_REJECTED": [NotificationChannel.DASHBOARD, NotificationChannel.EMAIL],
    }

    router = NotificationRouter(
        notifiers=[dashboard, email, sms],
        routing_rules=routing_rules
    )

    # -------------------------------------------------------------------------
    # CASE 1: REFERENCE PAPER PATH
    # -------------------------------------------------------------------------
    # Safe default path:
    # - internal order created
    # - paper adapter fills it
    # - dashboard receives routine visibility
    # -------------------------------------------------------------------------
    paper_engine = ExecutionEngineWithExtensions(
        broker_adapter=PaperBrokerAdapter(),
        notification_router=router
    )

    decision_1 = make_decision(
        symbol="AAPL",
        side=Side.BUY,
        quantity=10,
        intended_price=212.40,
        stop_price=208.00,
        rationale="Reference PaperSim order with dashboard alerting."
    )
    response_1 = paper_engine.submit_approved_decision(decision_1)
    print_response("CASE 1 - PAPER ADAPTER / DASHBOARD ALERT PATH", response_1)

    # -------------------------------------------------------------------------
    # CASE 2: SAFETY BLOCK WITH ESCALATION
    # -------------------------------------------------------------------------
    # This proves that:
    # - messaging respects execution safety
    # - adapters do not bypass the safety gate
    # - blocked conditions can be escalated to email and SMS
    # -------------------------------------------------------------------------
    paper_engine.set_safety_state(
        mode=ExecutionSafetyMode.PAUSED,
        block_reason="FEED_STALE"
    )

    decision_2 = make_decision(
        symbol="MSFT",
        side=Side.BUY,
        quantity=5,
        intended_price=416.20,
        stop_price=410.00,
        rationale="Blocked trade should escalate through notifications."
    )
    response_2 = paper_engine.submit_approved_decision(decision_2)
    print_response("CASE 2 - SAFETY BLOCK / EMAIL + SMS + DASHBOARD ALERTS", response_2)

    # -------------------------------------------------------------------------
    # CASE 3: BROKER ADAPTER DRY RUN
    # -------------------------------------------------------------------------
    # This is the correct extension step after PaperSim:
    # - translate the internal order into broker-shaped payload
    # - inspect the payload
    # - do NOT send anything live
    # -------------------------------------------------------------------------
    dry_run_engine = ExecutionEngineWithExtensions(
        broker_adapter=BrokerAdapterTemplate(adapter_name="AlpacaTemplateAdapter", dry_run=True),
        notification_router=router
    )

    decision_3 = make_decision(
        symbol="NVDA",
        side=Side.SELL,
        quantity=3,
        intended_price=918.75,
        stop_price=928.00,
        rationale="Translate internal order to broker payload without live routing."
    )
    response_3 = dry_run_engine.submit_approved_decision(decision_3)
    print_response("CASE 3 - BROKER ADAPTER DRY RUN / PAYLOAD TRANSLATION ONLY", response_3)

    # -------------------------------------------------------------------------
    # CASE 4: TEMPLATE ADAPTER REFUSES LIVE ROUTING
    # -------------------------------------------------------------------------
    # This is deliberate and educational.
    # The presence of an adapter class is NOT the same thing as a safe,
    # production-ready broker integration.
    # -------------------------------------------------------------------------
    template_live_blocked_engine = ExecutionEngineWithExtensions(
        broker_adapter=BrokerAdapterTemplate(adapter_name="IBKRTemplateAdapter", dry_run=False),
        notification_router=router
    )

    decision_4 = make_decision(
        symbol="AMZN",
        side=Side.BUY,
        quantity=2,
        intended_price=183.10,
        stop_price=179.00,
        rationale="Show why template adapter is not the same as production live routing."
    )
    response_4 = template_live_blocked_engine.submit_approved_decision(decision_4)
    print_response("CASE 4 - TEMPLATE ADAPTER / LIVE ROUTING NOT IMPLEMENTED", response_4)

    # -------------------------------------------------------------------------
    # FINAL INSPECTION OUTPUTS
    # -------------------------------------------------------------------------
    print_section("PAPER ENGINE ORDER SNAPSHOT", paper_engine.get_order_snapshot())
    print_section("PAPER ENGINE EVENT SNAPSHOT", paper_engine.get_event_snapshot())
    print_section("DRY RUN ENGINE ORDER SNAPSHOT", dry_run_engine.get_order_snapshot())
    print_section("DRY RUN ENGINE EVENT SNAPSHOT", dry_run_engine.get_event_snapshot())
    print_section("NOTIFICATION SNAPSHOT", [router.snapshot()])


if __name__ == "__main__":
    run_demo()