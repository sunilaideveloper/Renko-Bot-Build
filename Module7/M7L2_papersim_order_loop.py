from dataclasses import dataclass, asdict, field
from enum import Enum
from typing import Dict, List
from datetime import datetime
import uuid


# ============================================================
# MODULE 7 - LESSON 2
# BUILD THE PAPERSIM ORDER LOOP
# ------------------------------------------------------------
# PURPOSE
# This teaching file builds the first real execution loop for
# Module 7.
#
# It demonstrates:
# 1. Approved decisions entering the execution layer
# 2. Paper order creation and storage
# 3. Simple explicit fill logic
# 4. Position tracking
# 5. Simulated unrealized and realized P&L
# 6. Linking fills back to strategy and risk decisions
# 7. Execution events for later logs / dashboard / audit use
#
# TEACHING ASSUMPTION USED HERE
# - Market orders are submitted on one bar
# - They become eligible on the next bar
# - They fill at the next bar open
# - Fills are full fills
#
# This is a CLEAN REFERENCE TEACHING PATH.
# It is not trying to be a full broker simulator yet.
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
    FILLED = "FILLED"


class ExecutionEventType(str, Enum):
    ORDER_SUBMITTED = "ORDER_SUBMITTED"
    ORDER_FILLED = "ORDER_FILLED"
    POSITION_UPDATED = "POSITION_UPDATED"
    MARK_TO_MARKET = "MARK_TO_MARKET"


# ============================================================
# INPUT / DECISION OBJECTS
# ------------------------------------------------------------
# These come INTO the PaperSim layer.
# ============================================================

@dataclass
class ApprovedExecutionDecision:
    """
    This is the execution-layer input for Lesson 2.

    It already assumes:
    - strategy has proposed something
    - risk has approved it

    The PaperSim loop should not re-decide whether the trade is
    allowed. Its job is to ACT on approved decisions.

    strategy_decision_id:
        Links the later fill back to the original strategy event.

    risk_decision_id:
        Links the later fill back to the final risk verdict.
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
    Simple market bar used by the PaperSim loop.

    For this lesson, fills occur at the NEXT bar open.
    The close is used for mark-to-market updates.
    """
    symbol: str
    bar_index: int
    timestamp: str
    open: float
    high: float
    low: float
    close: float


@dataclass
class InstrumentSpec:
    """
    Instrument economics needed for P&L.

    point_value:
        Money value of a 1-point move for one unit / contract.
    """
    symbol: str
    point_value: float


# ============================================================
# EXECUTION OBJECTS
# ------------------------------------------------------------
# These are CREATED BY the PaperSim layer.
# ============================================================

@dataclass
class PaperOrder:
    """
    Stored paper order.

    submit_bar_index:
        The bar on which the order was created.

    eligible_fill_bar_index:
        The first bar on which the order is allowed to fill.
        In this lesson, that is the next bar after submission.
    """
    order_id: str
    symbol: str
    side: OrderSide
    quantity: int
    order_type: OrderType
    status: OrderStatus
    submit_bar_index: int
    eligible_fill_bar_index: int
    source_setup: str
    strategy_decision_id: str
    risk_decision_id: str
    risk_summary: str


@dataclass
class FillRecord:
    """
    Simulated fill record.

    This is the key output of the PaperSim loop.
    It links execution back to:
    - strategy
    - risk
    - order
    """
    fill_id: str
    order_id: str
    symbol: str
    side: OrderSide
    quantity: int
    fill_price: float
    fill_bar_index: int
    timestamp: str
    source_setup: str
    strategy_decision_id: str
    risk_decision_id: str
    risk_summary: str


@dataclass
class PositionState:
    """
    Position state for one symbol.

    quantity:
        Signed quantity.
        +ve = long
        -ve = short
        0   = flat

    average_price:
        Average entry price of the current open position.

    realized_pnl_money:
        Money already booked by reducing or closing positions.

    unrealized_pnl_money:
        Current marked P&L on the open position.
    """
    symbol: str
    quantity: int = 0
    average_price: float = 0.0
    last_mark_price: float = 0.0
    realized_pnl_money: float = 0.0
    unrealized_pnl_money: float = 0.0


@dataclass
class ExecutionEvent:
    """
    Event emitted by the PaperSim loop.

    These are what later feed:
    - logs
    - dashboard views
    - audit trails
    - replay tools
    """
    event_id: str
    event_type: ExecutionEventType
    timestamp: str
    message: str
    order_id: str | None = None
    fill_id: str | None = None
    symbol: str | None = None


@dataclass
class PaperSimState:
    """
    Visible state owned by the PaperSim engine.
    """
    orders: List[PaperOrder] = field(default_factory=list)
    fills: List[FillRecord] = field(default_factory=list)
    positions: Dict[str, PositionState] = field(default_factory=dict)
    events: List[ExecutionEvent] = field(default_factory=list)


# ============================================================
# UTILITY HELPERS
# ============================================================

def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def side_to_signed_qty(side: OrderSide, quantity: int) -> int:
    """
    BUY  -> positive signed quantity
    SELL -> negative signed quantity
    """
    return quantity if side == OrderSide.BUY else -quantity


def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


# ============================================================
# PAPERSIM ENGINE
# ------------------------------------------------------------
# This is the main lesson engine.
# ============================================================

class PaperSimEngine:
    """
    Simple PaperSim execution engine for Lesson 2.

    Teaching design:
    - orders are submitted into state
    - orders fill at the next bar open
    - full fills only
    - positions update after fills
    - mark-to-market updates on every processed bar close
    """

    def __init__(self, instrument_specs: Dict[str, InstrumentSpec]) -> None:
        self.instrument_specs = instrument_specs
        self.state = PaperSimState()

    # --------------------------------------------------------
    # EVENT EMISSION
    # --------------------------------------------------------
    def emit_event(
        self,
        event_type: ExecutionEventType,
        message: str,
        order_id: str | None = None,
        fill_id: str | None = None,
        symbol: str | None = None
    ) -> None:
        """
        Append one visible execution event to the state log.
        """
        self.state.events.append(
            ExecutionEvent(
                event_id=new_id("evt"),
                event_type=event_type,
                timestamp=now_iso(),
                message=message,
                order_id=order_id,
                fill_id=fill_id,
                symbol=symbol
            )
        )

    # --------------------------------------------------------
    # ORDER SUBMISSION
    # --------------------------------------------------------
    def submit_approved_decision(
        self,
        decision: ApprovedExecutionDecision,
        current_bar_index: int
    ) -> PaperOrder:
        """
        Convert an approved decision into a stored paper order.

        IMPORTANT:
        The order is NOT filled immediately.
        It becomes eligible on the next bar.
        """
        order = PaperOrder(
            order_id=new_id("ord"),
            symbol=decision.symbol,
            side=decision.side,
            quantity=decision.quantity,
            order_type=decision.order_type,
            status=OrderStatus.SUBMITTED,
            submit_bar_index=current_bar_index,
            eligible_fill_bar_index=current_bar_index + 1,
            source_setup=decision.setup_name,
            strategy_decision_id=decision.strategy_decision_id,
            risk_decision_id=decision.risk_decision_id,
            risk_summary=decision.risk_summary
        )

        self.state.orders.append(order)

        self.emit_event(
            event_type=ExecutionEventType.ORDER_SUBMITTED,
            order_id=order.order_id,
            symbol=order.symbol,
            message=(
                f"Paper order submitted for {order.symbol} "
                f"{order.side.value} {order.quantity}. "
                f"Eligible to fill on bar {order.eligible_fill_bar_index}."
            )
        )

        return order

    # --------------------------------------------------------
    # BAR PROCESSING
    # --------------------------------------------------------
    def process_bar(self, bar: MarketBar) -> None:
        """
        Process one market bar through the PaperSim loop.

        Flow:
        1. Fill any eligible submitted orders at the bar open
        2. Mark open positions in this symbol to the bar close
        """
        self._fill_eligible_orders_at_bar_open(bar)
        self._mark_positions_to_close(bar)

    def _fill_eligible_orders_at_bar_open(self, bar: MarketBar) -> None:
        """
        Fill all eligible submitted MARKET orders at the next bar open.
        """
        for order in self.state.orders:
            if order.status != OrderStatus.SUBMITTED:
                continue

            if order.symbol != bar.symbol:
                continue

            if order.eligible_fill_bar_index != bar.bar_index:
                continue

            fill = FillRecord(
                fill_id=new_id("fill"),
                order_id=order.order_id,
                symbol=order.symbol,
                side=order.side,
                quantity=order.quantity,
                fill_price=bar.open,
                fill_bar_index=bar.bar_index,
                timestamp=bar.timestamp,
                source_setup=order.source_setup,
                strategy_decision_id=order.strategy_decision_id,
                risk_decision_id=order.risk_decision_id,
                risk_summary=order.risk_summary
            )

            order.status = OrderStatus.FILLED
            self.state.fills.append(fill)

            self.emit_event(
                event_type=ExecutionEventType.ORDER_FILLED,
                order_id=order.order_id,
                fill_id=fill.fill_id,
                symbol=fill.symbol,
                message=(
                    f"Paper order {order.order_id} filled at {fill.fill_price:.2f} "
                    f"on bar {bar.bar_index}."
                )
            )

            self._apply_fill_to_position(fill)

    # --------------------------------------------------------
    # POSITION / P&L LOGIC
    # --------------------------------------------------------
    def _get_or_create_position(self, symbol: str) -> PositionState:
        if symbol not in self.state.positions:
            self.state.positions[symbol] = PositionState(symbol=symbol)
        return self.state.positions[symbol]

    def _apply_fill_to_position(self, fill: FillRecord) -> None:
        """
        Apply one fill to the symbol position.

        This function handles:
        - opening a new position
        - adding to an existing position
        - reducing an existing position
        - fully closing a position
        - flipping a position

        P&L rules:
        - Realized P&L is booked when a fill reduces or closes
          an existing position.
        - Average price is maintained for the open remainder.
        """
        spec = self.instrument_specs[fill.symbol]
        position = self._get_or_create_position(fill.symbol)

        existing_qty = position.quantity
        fill_signed_qty = side_to_signed_qty(fill.side, fill.quantity)

        # CASE 1: no existing position -> open new position
        if existing_qty == 0:
            position.quantity = fill_signed_qty
            position.average_price = fill.fill_price
            position.last_mark_price = fill.fill_price
            position.unrealized_pnl_money = 0.0

            self.emit_event(
                event_type=ExecutionEventType.POSITION_UPDATED,
                order_id=fill.order_id,
                fill_id=fill.fill_id,
                symbol=fill.symbol,
                message=(
                    f"Opened new position in {fill.symbol}. "
                    f"Quantity = {position.quantity}, average price = {position.average_price:.2f}."
                )
            )
            return

        # CASE 2: same direction -> increase position
        if existing_qty * fill_signed_qty > 0:
            new_total_qty = existing_qty + fill_signed_qty

            weighted_cost = (
                abs(existing_qty) * position.average_price +
                abs(fill_signed_qty) * fill.fill_price
            )

            position.quantity = new_total_qty
            position.average_price = weighted_cost / abs(new_total_qty)
            position.last_mark_price = fill.fill_price

            self.emit_event(
                event_type=ExecutionEventType.POSITION_UPDATED,
                order_id=fill.order_id,
                fill_id=fill.fill_id,
                symbol=fill.symbol,
                message=(
                    f"Increased position in {fill.symbol}. "
                    f"Quantity = {position.quantity}, average price = {position.average_price:.2f}."
                )
            )
            return

        # CASE 3: opposite direction -> reduce, close, or flip
        closing_qty = min(abs(existing_qty), abs(fill_signed_qty))

        # Realized P&L from the portion that closes old exposure
        if existing_qty > 0:
            # Existing long reduced by SELL fill
            realized_points = fill.fill_price - position.average_price
        else:
            # Existing short reduced by BUY fill
            realized_points = position.average_price - fill.fill_price

        realized_money = realized_points * closing_qty * spec.point_value
        position.realized_pnl_money += realized_money

        remaining_qty = existing_qty + fill_signed_qty

        # Fully flat after the fill
        if remaining_qty == 0:
            position.quantity = 0
            position.average_price = 0.0
            position.last_mark_price = fill.fill_price
            position.unrealized_pnl_money = 0.0

            self.emit_event(
                event_type=ExecutionEventType.POSITION_UPDATED,
                order_id=fill.order_id,
                fill_id=fill.fill_id,
                symbol=fill.symbol,
                message=(
                    f"Closed position in {fill.symbol}. "
                    f"Realized P&L added = ${realized_money:.2f}. "
                    f"Position now flat."
                )
            )
            return

        # Partially reduced but still same original direction
        if existing_qty * remaining_qty > 0:
            position.quantity = remaining_qty
            position.last_mark_price = fill.fill_price
            # Average price stays the same for the remaining open portion

            self.emit_event(
                event_type=ExecutionEventType.POSITION_UPDATED,
                order_id=fill.order_id,
                fill_id=fill.fill_id,
                symbol=fill.symbol,
                message=(
                    f"Reduced position in {fill.symbol}. "
                    f"Remaining quantity = {position.quantity}. "
                    f"Realized P&L added = ${realized_money:.2f}."
                )
            )
            return

        # Flipped position: remaining_qty is opposite sign
        position.quantity = remaining_qty
        position.average_price = fill.fill_price
        position.last_mark_price = fill.fill_price
        position.unrealized_pnl_money = 0.0

        self.emit_event(
            event_type=ExecutionEventType.POSITION_UPDATED,
            order_id=fill.order_id,
            fill_id=fill.fill_id,
            symbol=fill.symbol,
            message=(
                f"Flipped position in {fill.symbol}. "
                f"New quantity = {position.quantity}, new average price = {position.average_price:.2f}. "
                f"Realized P&L added = ${realized_money:.2f}."
            )
        )

    def _mark_positions_to_close(self, bar: MarketBar) -> None:
        """
        Mark the position in this bar's symbol to the current bar close.

        This creates unrealized P&L visibility on every processed bar.
        """
        if bar.symbol not in self.state.positions:
            return

        position = self.state.positions[bar.symbol]

        if position.quantity == 0:
            position.last_mark_price = bar.close
            position.unrealized_pnl_money = 0.0
            return

        spec = self.instrument_specs[bar.symbol]
        position.last_mark_price = bar.close

        if position.quantity > 0:
            unrealized_points = bar.close - position.average_price
        else:
            unrealized_points = position.average_price - bar.close

        position.unrealized_pnl_money = (
            unrealized_points * abs(position.quantity) * spec.point_value
        )

        self.emit_event(
            event_type=ExecutionEventType.MARK_TO_MARKET,
            symbol=bar.symbol,
            message=(
                f"Mark-to-market update for {bar.symbol}. "
                f"Quantity = {position.quantity}, "
                f"mark = {bar.close:.2f}, "
                f"unrealized P&L = ${position.unrealized_pnl_money:.2f}."
            )
        )


# ============================================================
# DISPLAY HELPERS
# ------------------------------------------------------------
# These keep the console walkthrough readable for students.
# ============================================================

def print_separator(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_decision(decision: ApprovedExecutionDecision) -> None:
    print("APPROVED EXECUTION DECISION")
    for key, value in asdict(decision).items():
        print(f"{key}: {value}")


def print_state_snapshot(engine: PaperSimEngine, label: str) -> None:
    print(f"\nSTATE SNAPSHOT - {label}")

    print("\nORDERS")
    if engine.state.orders:
        for order in engine.state.orders:
            print(asdict(order))
    else:
        print("[]")

    print("\nFILLS")
    if engine.state.fills:
        for fill in engine.state.fills:
            print(asdict(fill))
    else:
        print("[]")

    print("\nPOSITIONS")
    if engine.state.positions:
        for _, pos in engine.state.positions.items():
            print(asdict(pos))
    else:
        print("{}")

    print("\nEVENTS")
    if engine.state.events:
        for event in engine.state.events:
            print(asdict(event))
    else:
        print("[]")


# ============================================================
# DEMO DATA
# ------------------------------------------------------------
# We use a simple sequence:
#
# 1. submit long entry decision on bar 0
# 2. fill at bar 1 open
# 3. mark position over bars 1-2
# 4. submit exit decision on bar 2
# 5. fill exit at bar 3 open
#
# This proves:
# - paper orders
# - fill logic
# - position tracking
# - unrealized / realized P&L
# - linkage back to strategy and risk IDs
# ============================================================

def build_demo_bars() -> List[MarketBar]:
    return [
        MarketBar(symbol="MES", bar_index=0, timestamp="2026-03-24T14:30:00Z", open=5100.00, high=5102.00, low=5099.00, close=5101.00),
        MarketBar(symbol="MES", bar_index=1, timestamp="2026-03-24T14:31:00Z", open=5101.00, high=5103.00, low=5100.50, close=5102.50),
        MarketBar(symbol="MES", bar_index=2, timestamp="2026-03-24T14:32:00Z", open=5102.50, high=5104.50, low=5102.00, close=5104.00),
        MarketBar(symbol="MES", bar_index=3, timestamp="2026-03-24T14:33:00Z", open=5106.00, high=5106.50, low=5105.00, close=5105.50),
    ]


def build_entry_decision() -> ApprovedExecutionDecision:
    return ApprovedExecutionDecision(
        symbol="MES",
        side=OrderSide.BUY,
        quantity=2,
        order_type=OrderType.MARKET,
        reference_price=5100.00,
        setup_name="renko_pullback_entry",
        strategy_decision_id="strat_dec_001",
        risk_decision_id="risk_dec_001",
        risk_summary="APPROVED: entry long allowed with final size 2."
    )


def build_exit_decision() -> ApprovedExecutionDecision:
    return ApprovedExecutionDecision(
        symbol="MES",
        side=OrderSide.SELL,
        quantity=2,
        order_type=OrderType.MARKET,
        reference_price=5104.00,
        setup_name="sma_exit_signal",
        strategy_decision_id="strat_dec_002",
        risk_decision_id="risk_dec_002",
        risk_summary="APPROVED: exit long allowed with final size 2."
    )


# ============================================================
# MAIN DEMO FLOW
# ============================================================

def main() -> None:
    instrument_specs = {
        "MES": InstrumentSpec(symbol="MES", point_value=5.0)
    }

    engine = PaperSimEngine(instrument_specs=instrument_specs)
    bars = build_demo_bars()

    # --------------------------------------------------------
    # STEP 1: Submit entry order on bar 0
    # --------------------------------------------------------
    entry_decision = build_entry_decision()
    print_separator("STEP 1 - SUBMIT ENTRY DECISION ON BAR 0")
    print_decision(entry_decision)
    engine.submit_approved_decision(entry_decision, current_bar_index=0)
    print_state_snapshot(engine, "after entry submission")

    # --------------------------------------------------------
    # STEP 2: Process bar 1
    # Entry should fill at bar 1 open = 5101.00
    # Position should become long 2 MES
    # Unrealized P&L should then be marked to bar 1 close = 5102.50
    # --------------------------------------------------------
    print_separator("STEP 2 - PROCESS BAR 1")
    engine.process_bar(bars[1])
    print_state_snapshot(engine, "after processing bar 1")

    # --------------------------------------------------------
    # STEP 3: Process bar 2
    # No new fill here yet, but unrealized P&L should update
    # using the bar 2 close = 5104.00
    # --------------------------------------------------------
    print_separator("STEP 3 - PROCESS BAR 2")
    engine.process_bar(bars[2])
    print_state_snapshot(engine, "after processing bar 2")

    # --------------------------------------------------------
    # STEP 4: Submit exit order on bar 2
    # It will become eligible on bar 3
    # --------------------------------------------------------
    exit_decision = build_exit_decision()
    print_separator("STEP 4 - SUBMIT EXIT DECISION ON BAR 2")
    print_decision(exit_decision)
    engine.submit_approved_decision(exit_decision, current_bar_index=2)
    print_state_snapshot(engine, "after exit submission")

    # --------------------------------------------------------
    # STEP 5: Process bar 3
    # Exit should fill at bar 3 open = 5106.00
    # Realized P&L on the 2-lot MES long:
    # Entry fill = 5101.00
    # Exit fill  = 5106.00
    # Gain       = 5.00 points
    # MES value  = $5/point
    # Qty        = 2
    # Realized   = 5 * 5 * 2 = $50
    # --------------------------------------------------------
    print_separator("STEP 5 - PROCESS BAR 3")
    engine.process_bar(bars[3])
    print_state_snapshot(engine, "after processing bar 3")


if __name__ == "__main__":
    main()