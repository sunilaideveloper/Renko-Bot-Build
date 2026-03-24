from dataclasses import dataclass, asdict
from enum import Enum
from math import floor
from typing import Optional, List


# ============================================================
# MODULE 6 - LESSON 4
# STOP AND INVALIDATION-AWARE RISK RULES
# ------------------------------------------------------------
# PURPOSE
# This teaching file demonstrates how the risk layer can:
#
# 1. Inspect both STOP and INVALIDATION levels
# 2. Check whether the trade structure is coherent
# 3. Classify the stop / invalidation relationship
# 4. Choose a sensible sizing distance
# 5. Reject trades whose stop logic is too weak relative
#    to the idea's invalidation point
#
# This lesson sits BETWEEN:
# - Lesson 2 fixed-risk sizing
# - Lesson 3 portfolio/account veto logic
#
# The goal here is trade-level structural discipline.
# ============================================================


# ============================================================
# ENUMS
# ============================================================

class Direction(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


class RelationshipType(str, Enum):
    ALIGNED = "ALIGNED"
    BUFFERED_BEYOND_INVALIDATION = "BUFFERED_BEYOND_INVALIDATION"
    TIGHTER_THAN_INVALIDATION = "TIGHTER_THAN_INVALIDATION"
    INVALID_STRUCTURE = "INVALID_STRUCTURE"


class StructureStatus(str, Enum):
    APPROVED = "APPROVED"
    APPROVED_WITH_WARNING = "APPROVED_WITH_WARNING"
    REJECTED = "REJECTED"


# ============================================================
# DATA OBJECTS
# ============================================================

@dataclass
class InstrumentSpec:
    """
    Instrument economics.

    point_value:
        Money value of a 1-point move for one unit / contract.

    min_qty:
        Minimum tradable quantity.

    qty_step:
        Quantity increment.

    max_qty:
        Hard cap to stop unrealistic sizes.
    """
    symbol: str
    point_value: float
    min_qty: int = 1
    qty_step: int = 1
    max_qty: int = 100000


@dataclass
class TradeProposal:
    """
    Proposed trade from the strategy layer.

    stop_price:
        Operational exit level used to close the trade.

    invalidation_price:
        The deeper thesis-failure level. This is where the
        trade idea is considered wrong.

    target_price:
        Optional, included for reporting reward/risk.
    """
    symbol: str
    direction: Direction
    entry_price: float
    stop_price: float
    invalidation_price: float
    target_price: Optional[float] = None
    setup_name: str = "reference_setup"


@dataclass
class StopInvalidationConfig:
    """
    Lesson 4 configuration.

    risk_fraction:
        Fraction of equity risked per trade.

    allow_zero_size:
        If True, return zero units when the minimum tradable
        quantity exceeds the allowed risk budget.

    stop_buffer_tolerance_fraction:
        Maximum allowed distance that the stop may extend
        BEYOND invalidation, expressed as a fraction of the
        invalidation distance.

        Example:
        invalidation distance = 5 points
        tolerance_fraction = 0.25
        allowed extra buffer = 1.25 points

    use_conservative_invalidation_sizing:
        If True, the engine uses the larger of:
        - stop distance
        - invalidation distance

        This is useful when the operational stop is tighter
        than the true idea invalidation point.
    """
    risk_fraction: float
    allow_zero_size: bool = True
    stop_buffer_tolerance_fraction: float = 0.25
    use_conservative_invalidation_sizing: bool = True


@dataclass
class StopInvalidationResult:
    """
    Full result object for Lesson 4.

    This returns the whole decision chain so the student can
    understand what the engine did and why.
    """
    status: StructureStatus
    approved: bool
    reasons: List[str]
    notes: List[str]

    valid_stop_structure: bool
    valid_invalidation_structure: bool

    relationship_type: RelationshipType
    stop_distance_points: float
    invalidation_distance_points: float
    stop_vs_invalidation_gap_points: float
    allowed_stop_buffer_points: float

    effective_sizing_distance_points: float
    reward_risk_multiple_using_stop: Optional[float]
    reward_risk_multiple_using_effective_distance: Optional[float]

    equity: float
    risk_fraction: float
    risk_budget_money: float

    per_unit_stop_risk_money: float
    per_unit_effective_risk_money: float

    raw_units_using_stop: float
    raw_units_using_effective_distance: float
    final_units: int

    final_risk_at_stop_money: float
    final_risk_at_invalidation_money: float

    summary: str


# ============================================================
# BASIC HELPERS
# ============================================================

def absolute_distance(a: float, b: float) -> float:
    return abs(a - b)


def round_units_down_to_step(raw_units: float, min_qty: int, qty_step: int) -> int:
    """
    Round size down so the risk budget is never exceeded by
    rounding upward.
    """
    if raw_units <= 0:
        return 0

    stepped_units = floor(raw_units / qty_step) * qty_step

    if stepped_units < min_qty:
        return 0

    return int(stepped_units)


def calculate_reward_risk(target_distance: Optional[float], risk_distance: float) -> Optional[float]:
    """
    Basic reward/risk helper for reporting.
    """
    if target_distance is None or risk_distance <= 0:
        return None
    return target_distance / risk_distance


# ============================================================
# STRUCTURE VALIDATION
# ------------------------------------------------------------
# We validate stop and invalidation separately because the
# student needs to understand that BOTH matter.
# ============================================================

def validate_stop_structure(trade: TradeProposal) -> tuple[bool, str]:
    """
    Check whether the stop is on the correct side of entry.
    """
    if trade.direction == Direction.LONG and trade.stop_price >= trade.entry_price:
        return False, "Invalid LONG stop: stop must be below entry."

    if trade.direction == Direction.SHORT and trade.stop_price <= trade.entry_price:
        return False, "Invalid SHORT stop: stop must be above entry."

    return True, "Stop structure valid."


def validate_invalidation_structure(trade: TradeProposal) -> tuple[bool, str]:
    """
    Check whether the invalidation level is on the correct side
    of entry for the proposed direction.
    """
    if trade.direction == Direction.LONG and trade.invalidation_price >= trade.entry_price:
        return False, "Invalid LONG invalidation: invalidation must be below entry."

    if trade.direction == Direction.SHORT and trade.invalidation_price <= trade.entry_price:
        return False, "Invalid SHORT invalidation: invalidation must be above entry."

    return True, "Invalidation structure valid."


# ============================================================
# RELATIONSHIP CLASSIFICATION
# ------------------------------------------------------------
# This is the core Lesson 4 logic.
#
# We classify how the operational stop relates to the deeper
# invalidation level of the trade idea.
# ============================================================

def classify_stop_invalidation_relationship(
    trade: TradeProposal,
    config: StopInvalidationConfig
) -> tuple[RelationshipType, float, float, float, float, List[str]]:
    """
    Returns:
    - relationship type
    - stop distance
    - invalidation distance
    - absolute gap between stop and invalidation
    - allowed extra stop buffer beyond invalidation
    - notes

    Relationship logic:
    1. ALIGNED
       stop and invalidation are the same level

    2. BUFFERED_BEYOND_INVALIDATION
       stop sits slightly beyond invalidation
       and the buffer is within tolerance

    3. TIGHTER_THAN_INVALIDATION
       stop sits inside invalidation
       meaning the trade exits before the thesis is fully broken

    4. INVALID_STRUCTURE
       stop sits too far beyond invalidation
       relative to the allowed tolerance
    """
    notes: List[str] = []

    stop_distance = absolute_distance(trade.entry_price, trade.stop_price)
    invalidation_distance = absolute_distance(trade.entry_price, trade.invalidation_price)
    gap = absolute_distance(trade.stop_price, trade.invalidation_price)

    allowed_buffer = invalidation_distance * config.stop_buffer_tolerance_fraction

    # Exact alignment
    if trade.stop_price == trade.invalidation_price:
        return (
            RelationshipType.ALIGNED,
            stop_distance,
            invalidation_distance,
            gap,
            allowed_buffer,
            ["Stop and invalidation are aligned."]
        )

    # LONG cases
    if trade.direction == Direction.LONG:
        # stop lower than invalidation -> stop is beyond invalidation
        if trade.stop_price < trade.invalidation_price:
            if gap <= allowed_buffer:
                return (
                    RelationshipType.BUFFERED_BEYOND_INVALIDATION,
                    stop_distance,
                    invalidation_distance,
                    gap,
                    allowed_buffer,
                    ["Stop sits slightly beyond invalidation within allowed buffer."]
                )
            return (
                RelationshipType.INVALID_STRUCTURE,
                stop_distance,
                invalidation_distance,
                gap,
                allowed_buffer,
                ["Stop sits too far beyond invalidation for a LONG trade."]
            )

        # stop higher than invalidation -> tighter-than-invalidation
        if trade.stop_price > trade.invalidation_price:
            return (
                RelationshipType.TIGHTER_THAN_INVALIDATION,
                stop_distance,
                invalidation_distance,
                gap,
                allowed_buffer,
                ["Stop is tighter than invalidation. Conservative sizing may be appropriate."]
            )

    # SHORT cases
    if trade.direction == Direction.SHORT:
        # stop higher than invalidation -> stop is beyond invalidation
        if trade.stop_price > trade.invalidation_price:
            if gap <= allowed_buffer:
                return (
                    RelationshipType.BUFFERED_BEYOND_INVALIDATION,
                    stop_distance,
                    invalidation_distance,
                    gap,
                    allowed_buffer,
                    ["Stop sits slightly beyond invalidation within allowed buffer."]
                )
            return (
                RelationshipType.INVALID_STRUCTURE,
                stop_distance,
                invalidation_distance,
                gap,
                allowed_buffer,
                ["Stop sits too far beyond invalidation for a SHORT trade."]
            )

        # stop lower than invalidation -> tighter-than-invalidation
        if trade.stop_price < trade.invalidation_price:
            return (
                RelationshipType.TIGHTER_THAN_INVALIDATION,
                stop_distance,
                invalidation_distance,
                gap,
                allowed_buffer,
                ["Stop is tighter than invalidation. Conservative sizing may be appropriate."]
            )

    # Defensive fallback
    return (
        RelationshipType.INVALID_STRUCTURE,
        stop_distance,
        invalidation_distance,
        gap,
        allowed_buffer,
        ["Unable to classify stop/invalidation relationship."]
    )


# ============================================================
# SIZING LOGIC
# ------------------------------------------------------------
# Key Lesson 4 idea:
# if the stop is tighter than invalidation, we may choose to
# size using the larger structural distance instead.
# ============================================================

def evaluate_stop_invalidation_risk(
    trade: TradeProposal,
    instrument: InstrumentSpec,
    equity: float,
    config: StopInvalidationConfig
) -> StopInvalidationResult:
    """
    Full Lesson 4 evaluation:
    - validate stop structure
    - validate invalidation structure
    - classify the relationship
    - choose effective sizing distance
    - calculate position size
    - report both stop-risk and invalidation-risk views
    """
    reasons: List[str] = []
    notes: List[str] = []

    valid_stop, stop_msg = validate_stop_structure(trade)
    valid_invalidation, invalidation_msg = validate_invalidation_structure(trade)

    if not valid_stop:
        reasons.append(stop_msg)

    if not valid_invalidation:
        reasons.append(invalidation_msg)

    # Distances for reporting, even if invalid
    stop_distance = absolute_distance(trade.entry_price, trade.stop_price)
    invalidation_distance = absolute_distance(trade.entry_price, trade.invalidation_price)
    target_distance = (
        absolute_distance(trade.entry_price, trade.target_price)
        if trade.target_price is not None else None
    )

    allowed_buffer = invalidation_distance * config.stop_buffer_tolerance_fraction
    relationship_type = RelationshipType.INVALID_STRUCTURE
    gap = absolute_distance(trade.stop_price, trade.invalidation_price)

    if valid_stop and valid_invalidation:
        relationship_type, stop_distance, invalidation_distance, gap, allowed_buffer, relationship_notes = (
            classify_stop_invalidation_relationship(trade, config)
        )
        notes.extend(relationship_notes)

        if relationship_type == RelationshipType.INVALID_STRUCTURE:
            reasons.append("Trade rejected because stop is too far beyond invalidation.")
    else:
        notes.append("Relationship classification skipped because stop or invalidation structure is invalid.")

    # Effective sizing distance:
    # conservative choice = larger of stop and invalidation distance
    if config.use_conservative_invalidation_sizing:
        effective_sizing_distance = max(stop_distance, invalidation_distance)
        notes.append(
            "Effective sizing distance uses the larger of stop distance and invalidation distance."
        )
    else:
        effective_sizing_distance = stop_distance
        notes.append(
            "Effective sizing distance uses stop distance only."
        )

    risk_budget_money = equity * config.risk_fraction

    per_unit_stop_risk_money = stop_distance * instrument.point_value
    per_unit_effective_risk_money = effective_sizing_distance * instrument.point_value

    raw_units_using_stop = (
        risk_budget_money / per_unit_stop_risk_money
        if per_unit_stop_risk_money > 0 else 0.0
    )
    raw_units_using_effective = (
        risk_budget_money / per_unit_effective_risk_money
        if per_unit_effective_risk_money > 0 else 0.0
    )

    final_units = round_units_down_to_step(
        raw_units=raw_units_using_effective,
        min_qty=instrument.min_qty,
        qty_step=instrument.qty_step
    )

    if final_units > instrument.max_qty:
        final_units = instrument.max_qty
        notes.append(f"Final size capped at instrument max_qty={instrument.max_qty}.")

    minimum_effective_unit_risk = instrument.min_qty * per_unit_effective_risk_money
    if minimum_effective_unit_risk > risk_budget_money and config.allow_zero_size:
        final_units = 0
        reasons.append(
            "Minimum tradable size exceeds the allowed risk budget under effective sizing."
        )

    final_risk_at_stop_money = final_units * per_unit_stop_risk_money
    final_risk_at_invalidation_money = final_units * invalidation_distance * instrument.point_value

    rr_using_stop = calculate_reward_risk(target_distance, stop_distance)
    rr_using_effective = calculate_reward_risk(target_distance, effective_sizing_distance)

    # Status logic
    approved = len(reasons) == 0
    status = StructureStatus.APPROVED

    if reasons:
        approved = False
        status = StructureStatus.REJECTED
    elif relationship_type == RelationshipType.TIGHTER_THAN_INVALIDATION:
        status = StructureStatus.APPROVED_WITH_WARNING
        notes.append(
            "Trade approved, but stop is tighter than invalidation, so conservative sizing is especially important."
        )
    elif final_units == 0:
        status = StructureStatus.REJECTED
        approved = False

    # Summary
    if status == StructureStatus.REJECTED:
        summary = "Trade rejected. " + " | ".join(reasons)
    elif status == StructureStatus.APPROVED_WITH_WARNING:
        summary = (
            f"Trade approved with warning. Final size = {final_units}. "
            f"Sized using effective distance of {effective_sizing_distance:.2f} points."
        )
    else:
        summary = (
            f"Trade approved. Final size = {final_units}. "
            f"Effective sizing distance = {effective_sizing_distance:.2f} points."
        )

    return StopInvalidationResult(
        status=status,
        approved=approved,
        reasons=reasons,
        notes=notes,

        valid_stop_structure=valid_stop,
        valid_invalidation_structure=valid_invalidation,

        relationship_type=relationship_type,
        stop_distance_points=stop_distance,
        invalidation_distance_points=invalidation_distance,
        stop_vs_invalidation_gap_points=gap,
        allowed_stop_buffer_points=allowed_buffer,

        effective_sizing_distance_points=effective_sizing_distance,
        reward_risk_multiple_using_stop=rr_using_stop,
        reward_risk_multiple_using_effective_distance=rr_using_effective,

        equity=equity,
        risk_fraction=config.risk_fraction,
        risk_budget_money=risk_budget_money,

        per_unit_stop_risk_money=per_unit_stop_risk_money,
        per_unit_effective_risk_money=per_unit_effective_risk_money,

        raw_units_using_stop=raw_units_using_stop,
        raw_units_using_effective_distance=raw_units_using_effective,
        final_units=final_units,

        final_risk_at_stop_money=final_risk_at_stop_money,
        final_risk_at_invalidation_money=final_risk_at_invalidation_money,

        summary=summary
    )


# ============================================================
# DISPLAY HELPERS
# ============================================================

def print_separator(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_trade_and_config(
    trade: TradeProposal,
    instrument: InstrumentSpec,
    equity: float,
    config: StopInvalidationConfig
) -> None:
    print("TRADE PROPOSAL")
    for key, value in asdict(trade).items():
        print(f"{key}: {value}")

    print("\nINSTRUMENT")
    for key, value in asdict(instrument).items():
        print(f"{key}: {value}")

    print("\nACCOUNT / CONFIG")
    print(f"equity: {equity}")
    print(f"risk_fraction: {config.risk_fraction:.4f} ({config.risk_fraction * 100:.2f}%)")
    print(f"stop_buffer_tolerance_fraction: {config.stop_buffer_tolerance_fraction:.2%}")
    print(f"use_conservative_invalidation_sizing: {config.use_conservative_invalidation_sizing}")


def print_result(result: StopInvalidationResult) -> None:
    print("\nSTOP / INVALIDATION RESULT")
    print(f"status: {result.status.value}")
    print(f"approved: {result.approved}")
    print(f"summary: {result.summary}")

    print("\nSTRUCTURE")
    print(f"valid_stop_structure: {result.valid_stop_structure}")
    print(f"valid_invalidation_structure: {result.valid_invalidation_structure}")
    print(f"relationship_type: {result.relationship_type.value}")

    print("\nDISTANCES")
    print(f"stop_distance_points: {result.stop_distance_points:.2f}")
    print(f"invalidation_distance_points: {result.invalidation_distance_points:.2f}")
    print(f"stop_vs_invalidation_gap_points: {result.stop_vs_invalidation_gap_points:.2f}")
    print(f"allowed_stop_buffer_points: {result.allowed_stop_buffer_points:.2f}")
    print(f"effective_sizing_distance_points: {result.effective_sizing_distance_points:.2f}")

    print("\nRISK / SIZING")
    print(f"risk_budget_money: ${result.risk_budget_money:.2f}")
    print(f"per_unit_stop_risk_money: ${result.per_unit_stop_risk_money:.2f}")
    print(f"per_unit_effective_risk_money: ${result.per_unit_effective_risk_money:.2f}")
    print(f"raw_units_using_stop: {result.raw_units_using_stop:.4f}")
    print(f"raw_units_using_effective_distance: {result.raw_units_using_effective_distance:.4f}")
    print(f"final_units: {result.final_units}")
    print(f"final_risk_at_stop_money: ${result.final_risk_at_stop_money:.2f}")
    print(f"final_risk_at_invalidation_money: ${result.final_risk_at_invalidation_money:.2f}")

    print("\nREWARD / RISK")
    print(f"reward_risk_multiple_using_stop: {result.reward_risk_multiple_using_stop}")
    print(f"reward_risk_multiple_using_effective_distance: {result.reward_risk_multiple_using_effective_distance}")

    print("\nREASONS")
    if result.reasons:
        for reason in result.reasons:
            print(f"- {reason}")
    else:
        print("- None")

    print("\nNOTES")
    if result.notes:
        for note in result.notes:
            print(f"- {note}")
    else:
        print("- None")


# ============================================================
# DEMO CASES
# ------------------------------------------------------------
# We use four cases:
# 1. stop aligned with invalidation
# 2. stop slightly beyond invalidation (buffered)
# 3. stop tighter than invalidation
# 4. stop too far beyond invalidation -> rejected
# ============================================================

def run_demo_case(
    title: str,
    trade: TradeProposal,
    instrument: InstrumentSpec,
    equity: float,
    config: StopInvalidationConfig
) -> None:
    print_separator(title)
    print_trade_and_config(trade, instrument, equity, config)
    result = evaluate_stop_invalidation_risk(
        trade=trade,
        instrument=instrument,
        equity=equity,
        config=config
    )
    print_result(result)


def main() -> None:
    equity = 25_000.0
    config = StopInvalidationConfig(
        risk_fraction=0.01,
        allow_zero_size=True,
        stop_buffer_tolerance_fraction=0.25,
        use_conservative_invalidation_sizing=True
    )

    mes = InstrumentSpec(
        symbol="MES",
        point_value=5.0,
        min_qty=1,
        qty_step=1,
        max_qty=25
    )

    # --------------------------------------------------------
    # CASE 1: ALIGNED
    # stop and invalidation are the same
    # clean baseline case
    # --------------------------------------------------------
    case1 = TradeProposal(
        symbol="MES",
        direction=Direction.LONG,
        entry_price=5100.0,
        stop_price=5095.0,
        invalidation_price=5095.0,
        target_price=5112.5,
        setup_name="aligned_case"
    )

    run_demo_case(
        "CASE 1 - STOP ALIGNED WITH INVALIDATION",
        case1,
        mes,
        equity,
        config
    )

    # --------------------------------------------------------
    # CASE 2: BUFFERED BEYOND INVALIDATION
    # invalidation at 5095, stop at 5094 for a 1-point buffer
    # allowed because gap (1) <= 25% of invalidation distance (1.25)
    # --------------------------------------------------------
    case2 = TradeProposal(
        symbol="MES",
        direction=Direction.LONG,
        entry_price=5100.0,
        stop_price=5094.0,
        invalidation_price=5095.0,
        target_price=5114.0,
        setup_name="buffered_case"
    )

    run_demo_case(
        "CASE 2 - STOP SLIGHTLY BEYOND INVALIDATION",
        case2,
        mes,
        equity,
        config
    )

    # --------------------------------------------------------
    # CASE 3: TIGHTER THAN INVALIDATION
    # stop at 5098, invalidation at 5095
    # stop is tighter than the deeper thesis-failure level
    # conservative sizing should size off 5 points, not 2
    # --------------------------------------------------------
    case3 = TradeProposal(
        symbol="MES",
        direction=Direction.LONG,
        entry_price=5100.0,
        stop_price=5098.0,
        invalidation_price=5095.0,
        target_price=5112.5,
        setup_name="tight_stop_case"
    )

    run_demo_case(
        "CASE 3 - STOP TIGHTER THAN INVALIDATION",
        case3,
        mes,
        equity,
        config
    )

    # --------------------------------------------------------
    # CASE 4: TOO FAR BEYOND INVALIDATION
    # invalidation at 5095, stop at 5090
    # gap = 5 points, allowed buffer only 1.25
    # should be rejected as structurally too loose
    # --------------------------------------------------------
    case4 = TradeProposal(
        symbol="MES",
        direction=Direction.LONG,
        entry_price=5100.0,
        stop_price=5090.0,
        invalidation_price=5095.0,
        target_price=5120.0,
        setup_name="too_loose_case"
    )

    run_demo_case(
        "CASE 4 - STOP TOO FAR BEYOND INVALIDATION",
        case4,
        mes,
        equity,
        config
    )


if __name__ == "__main__":
    main()