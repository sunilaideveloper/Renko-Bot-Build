from dataclasses import dataclass, asdict
from enum import Enum
from math import floor
from typing import Optional


# ============================================================
# MODULE 6 - LESSON 2
# FIXED RISK POSITION SIZING
# ------------------------------------------------------------
# PURPOSE
# This teaching file shows how to turn:
#
# - account equity
# - chosen risk per trade
# - entry price
# - stop price
# - instrument point value
#
# into:
#
# - a raw position size
# - a rounded tradable size
# - a final allowed size after constraints
#
# This is NOT the full risk engine yet.
# It is the position sizing sub-assembly for Lesson 2.
#
# Later lessons will add:
# - daily loss vetoes
# - drawdown vetoes
# - exposure caps
# - portfolio-level blocks
# ============================================================


# ============================================================
# ENUMS
# ------------------------------------------------------------
# We use an explicit Direction enum so the logic stays readable.
# ============================================================

class Direction(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


# ============================================================
# DATA OBJECTS
# ------------------------------------------------------------
# These objects make the teaching flow much clearer.
# ============================================================

@dataclass
class InstrumentSpec:
    """
    Instrument trading economics.

    point_value:
        Money value of a 1-point move for 1 unit / contract.

    min_qty:
        Smallest tradable quantity.

    qty_step:
        Quantity increment.
        Example:
        - futures often use 1
        - some markets might use different increments

    max_qty:
        Hard cap to stop the sizing logic from producing
        an unrealistic position size.
    """
    symbol: str
    point_value: float
    min_qty: int = 1
    qty_step: int = 1
    max_qty: int = 100000


@dataclass
class TradeIdea:
    """
    A proposed trade from the strategy layer.

    This lesson assumes the trade has already been proposed.
    We are now sizing it.

    entry_price:
        Intended entry level.

    stop_price:
        Invalidation point used for risk sizing.

    target_price:
        Optional here, but included because it helps us report
        the reward/risk ratio for teaching purposes.
    """
    symbol: str
    direction: Direction
    entry_price: float
    stop_price: float
    target_price: Optional[float] = None
    setup_name: str = "reference_setup"


@dataclass
class SizingConfig:
    """
    Core sizing settings for Lesson 2.

    risk_fraction:
        Fraction of account equity risked on one trade.
        Example:
        0.01 means 1%

    allow_zero_size:
        If True, the function may return 0 units when the
        minimum tradable quantity would exceed the risk budget.
    """
    risk_fraction: float
    allow_zero_size: bool = True


@dataclass
class PositionSizingResult:
    """
    Full output from the position sizing engine.

    We return the WHOLE calculation chain so the student can
    understand what happened, not just see a final quantity.
    """
    valid_structure: bool
    structure_reason: str

    equity: float
    risk_fraction: float
    risk_budget_money: float

    stop_distance_points: float
    target_distance_points: Optional[float]
    per_unit_risk_money: float
    reward_risk_multiple: Optional[float]

    raw_units: float
    rounded_units: int
    final_units: int
    final_risk_money: float

    was_capped: bool
    cap_reason: Optional[str]

    affordable: bool
    summary: str


# ============================================================
# VALIDATION HELPERS
# ------------------------------------------------------------
# Lesson 2 is mainly about sizing, but the trade still needs
# basic structural sanity before we calculate anything.
# ============================================================

def validate_trade_structure(trade: TradeIdea) -> tuple[bool, str]:
    """
    Check whether the stop sits on the correct side of entry.

    LONG:
        stop must be below entry

    SHORT:
        stop must be above entry
    """
    if trade.direction == Direction.LONG:
        if trade.stop_price >= trade.entry_price:
            return False, "Invalid LONG structure: stop must be below entry."

    if trade.direction == Direction.SHORT:
        if trade.stop_price <= trade.entry_price:
            return False, "Invalid SHORT structure: stop must be above entry."

    return True, "Trade structure is valid."


def calculate_stop_distance_points(trade: TradeIdea) -> float:
    """
    Stop distance in price points.

    We use absolute distance because once the structure has
    been validated, the money risk depends only on distance.
    """
    return abs(trade.entry_price - trade.stop_price)


def calculate_target_distance_points(trade: TradeIdea) -> Optional[float]:
    """
    Optional target distance.

    This is not required for sizing itself, but it helps explain
    the trade's reward/risk ratio to the student.
    """
    if trade.target_price is None:
        return None
    return abs(trade.target_price - trade.entry_price)


def calculate_reward_risk_multiple(
    stop_distance_points: float,
    target_distance_points: Optional[float]
) -> Optional[float]:
    """
    Reward/risk multiple = target distance / stop distance.
    """
    if target_distance_points is None:
        return None
    if stop_distance_points <= 0:
        return None
    return target_distance_points / stop_distance_points


# ============================================================
# SIZING HELPERS
# ------------------------------------------------------------
# These functions form the clean calculation chain.
# ============================================================

def calculate_risk_budget_money(equity: float, risk_fraction: float) -> float:
    """
    Convert account equity and risk fraction into a money budget.

    Example:
    equity = 25,000
    risk_fraction = 0.01
    risk budget = 250
    """
    return equity * risk_fraction


def calculate_per_unit_risk_money(
    stop_distance_points: float,
    instrument: InstrumentSpec
) -> float:
    """
    Convert stop distance into money risk for one unit / contract.
    """
    return stop_distance_points * instrument.point_value


def round_units_down_to_step(raw_units: float, min_qty: int, qty_step: int) -> int:
    """
    Round the raw position size DOWN to a tradable quantity.

    Why round down?
    Because rounding up could exceed the risk budget.

    Example:
    raw_units = 10.8
    qty_step = 1
    -> rounded_units = 10
    """
    if raw_units <= 0:
        return 0

    stepped_units = floor(raw_units / qty_step) * qty_step

    if stepped_units < min_qty:
        return 0

    return int(stepped_units)


# ============================================================
# CORE POSITION SIZING FUNCTION
# ------------------------------------------------------------
# This is the main teaching function for Lesson 2.
# ============================================================

def size_position_fixed_risk(
    trade: TradeIdea,
    instrument: InstrumentSpec,
    equity: float,
    config: SizingConfig
) -> PositionSizingResult:
    """
    Size a trade using fixed risk per trade.

    Calculation chain:
    1. Validate structure
    2. Compute risk budget
    3. Compute stop distance
    4. Convert stop distance into money risk per unit
    5. Compute raw units
    6. Round down to tradable quantity
    7. Apply min/max constraints
    8. Return full explanation object
    """
    valid_structure, structure_reason = validate_trade_structure(trade)

    # --------------------------------------------------------
    # If the trade structure is invalid, we return a clean
    # empty result rather than forcing nonsense calculations.
    # --------------------------------------------------------
    if not valid_structure:
        return PositionSizingResult(
            valid_structure=False,
            structure_reason=structure_reason,
            equity=equity,
            risk_fraction=config.risk_fraction,
            risk_budget_money=0.0,
            stop_distance_points=0.0,
            target_distance_points=None,
            per_unit_risk_money=0.0,
            reward_risk_multiple=None,
            raw_units=0.0,
            rounded_units=0,
            final_units=0,
            final_risk_money=0.0,
            was_capped=False,
            cap_reason="Trade structure invalid",
            affordable=False,
            summary="Trade could not be sized because the stop structure is invalid."
        )

    # Core calculations
    risk_budget_money = calculate_risk_budget_money(equity, config.risk_fraction)
    stop_distance_points = calculate_stop_distance_points(trade)
    target_distance_points = calculate_target_distance_points(trade)
    reward_risk_multiple = calculate_reward_risk_multiple(
        stop_distance_points,
        target_distance_points
    )
    per_unit_risk_money = calculate_per_unit_risk_money(stop_distance_points, instrument)

    # Defensive check
    if per_unit_risk_money <= 0:
        return PositionSizingResult(
            valid_structure=False,
            structure_reason="Per-unit risk is zero or negative, so sizing cannot proceed.",
            equity=equity,
            risk_fraction=config.risk_fraction,
            risk_budget_money=risk_budget_money,
            stop_distance_points=stop_distance_points,
            target_distance_points=target_distance_points,
            per_unit_risk_money=per_unit_risk_money,
            reward_risk_multiple=reward_risk_multiple,
            raw_units=0.0,
            rounded_units=0,
            final_units=0,
            final_risk_money=0.0,
            was_capped=False,
            cap_reason="Per-unit risk invalid",
            affordable=False,
            summary="Trade could not be sized because the per-unit risk is invalid."
        )

    raw_units = risk_budget_money / per_unit_risk_money
    rounded_units = round_units_down_to_step(
        raw_units=raw_units,
        min_qty=instrument.min_qty,
        qty_step=instrument.qty_step
    )

    final_units = rounded_units
    was_capped = False
    cap_reason = None

    # --------------------------------------------------------
    # Constraint 1: max quantity cap
    # --------------------------------------------------------
    if final_units > instrument.max_qty:
        final_units = instrument.max_qty
        was_capped = True
        cap_reason = f"Quantity capped at instrument max_qty={instrument.max_qty}"

    # --------------------------------------------------------
    # Constraint 2: minimum size affordability
    # --------------------------------------------------------
    # If 1 minimum unit is too risky and zero-size is allowed,
    # the correct answer is no trade under this risk budget.
    # --------------------------------------------------------
    minimum_unit_risk = instrument.min_qty * per_unit_risk_money
    affordable = minimum_unit_risk <= risk_budget_money

    if not affordable and config.allow_zero_size:
        final_units = 0
        was_capped = True
        cap_reason = (
            f"Minimum tradable size ({instrument.min_qty}) exceeds the risk budget."
        )

    final_risk_money = final_units * per_unit_risk_money

    # Build a clean summary string for the lesson output
    if final_units == 0:
        summary = (
            f"Trade is not affordable under fixed risk sizing. "
            f"Risk budget = ${risk_budget_money:.2f}, "
            f"but minimum tradable risk = ${minimum_unit_risk:.2f}."
        )
    elif was_capped:
        summary = (
            f"Trade was sized successfully but constrained. "
            f"Final size = {final_units}, final risk = ${final_risk_money:.2f}. "
            f"Reason: {cap_reason}"
        )
    else:
        summary = (
            f"Trade was sized successfully. "
            f"Final size = {final_units}, final risk = ${final_risk_money:.2f} "
            f"against a budget of ${risk_budget_money:.2f}."
        )

    return PositionSizingResult(
        valid_structure=True,
        structure_reason=structure_reason,
        equity=equity,
        risk_fraction=config.risk_fraction,
        risk_budget_money=risk_budget_money,
        stop_distance_points=stop_distance_points,
        target_distance_points=target_distance_points,
        per_unit_risk_money=per_unit_risk_money,
        reward_risk_multiple=reward_risk_multiple,
        raw_units=raw_units,
        rounded_units=rounded_units,
        final_units=final_units,
        final_risk_money=final_risk_money,
        was_capped=was_capped,
        cap_reason=cap_reason,
        affordable=affordable,
        summary=summary
    )


# ============================================================
# DISPLAY HELPERS
# ------------------------------------------------------------
# Keep the printed output clear and teaching-friendly.
# ============================================================

def print_separator(title: str) -> None:
    print("\n" + "=" * 90)
    print(title)
    print("=" * 90)


def print_trade_and_instrument(trade: TradeIdea, instrument: InstrumentSpec, equity: float, config: SizingConfig) -> None:
    print("TRADE IDEA")
    for key, value in asdict(trade).items():
        print(f"{key}: {value}")

    print("\nINSTRUMENT SPEC")
    for key, value in asdict(instrument).items():
        print(f"{key}: {value}")

    print("\nACCOUNT / SIZING CONFIG")
    print(f"equity: {equity}")
    print(f"risk_fraction: {config.risk_fraction:.4f} ({config.risk_fraction * 100:.2f}%)")


def print_sizing_result(result: PositionSizingResult) -> None:
    print("\nPOSITION SIZING RESULT")
    print(f"valid_structure: {result.valid_structure}")
    print(f"structure_reason: {result.structure_reason}")
    print(f"risk_budget_money: ${result.risk_budget_money:.2f}")
    print(f"stop_distance_points: {result.stop_distance_points:.2f}")
    print(f"target_distance_points: {result.target_distance_points}")
    print(f"per_unit_risk_money: ${result.per_unit_risk_money:.2f}")
    print(f"reward_risk_multiple: {result.reward_risk_multiple}")
    print(f"raw_units: {result.raw_units:.4f}")
    print(f"rounded_units: {result.rounded_units}")
    print(f"final_units: {result.final_units}")
    print(f"final_risk_money: ${result.final_risk_money:.2f}")
    print(f"was_capped: {result.was_capped}")
    print(f"cap_reason: {result.cap_reason}")
    print(f"affordable: {result.affordable}")
    print(f"summary: {result.summary}")


# ============================================================
# DEMO CASES
# ------------------------------------------------------------
# We include three cases:
#
# 1. Clean MES example
# 2. Large stop -> smaller size
# 3. Minimum size too risky -> no trade
#
# This gives the student clear examples of:
# - normal sizing
# - stop-size relationship
# - sizing constraints
# ============================================================

def run_demo_case(
    case_name: str,
    trade: TradeIdea,
    instrument: InstrumentSpec,
    equity: float,
    config: SizingConfig
) -> None:
    print_separator(case_name)
    print_trade_and_instrument(trade, instrument, equity, config)
    result = size_position_fixed_risk(
        trade=trade,
        instrument=instrument,
        equity=equity,
        config=config
    )
    print_sizing_result(result)


def main() -> None:
    # Shared account config for demo
    equity = 25_000.00
    config = SizingConfig(risk_fraction=0.01, allow_zero_size=True)

    # --------------------------------------------------------
    # CASE 1: CLEAN MES EXAMPLE
    # --------------------------------------------------------
    # Entry = 5100
    # Stop  = 5095
    # Stop distance = 5 points
    # MES point value = $5
    # Per-contract risk = $25
    # Risk budget = $250
    # Expected size = 10 contracts
    # --------------------------------------------------------
    mes = InstrumentSpec(symbol="MES", point_value=5.0, min_qty=1, qty_step=1, max_qty=20)
    case1_trade = TradeIdea(
        symbol="MES",
        direction=Direction.LONG,
        entry_price=5100.00,
        stop_price=5095.00,
        target_price=5112.50,
        setup_name="mes_pullback"
    )

    run_demo_case(
        case_name="CASE 1 - CLEAN MES SIZING EXAMPLE",
        trade=case1_trade,
        instrument=mes,
        equity=equity,
        config=config
    )

    # --------------------------------------------------------
    # CASE 2: SAME ACCOUNT, WIDER STOP, SMALLER SIZE
    # --------------------------------------------------------
    # Stop distance now = 20 points
    # Per-contract risk = 20 * $5 = $100
    # Risk budget still = $250
    # Raw size = 2.5 contracts
    # Rounded size = 2 contracts
    # Final risk = $200
    # --------------------------------------------------------
    case2_trade = TradeIdea(
        symbol="MES",
        direction=Direction.LONG,
        entry_price=5100.00,
        stop_price=5080.00,
        target_price=5140.00,
        setup_name="mes_wide_stop"
    )

    run_demo_case(
        case_name="CASE 2 - WIDER STOP -> SMALLER SIZE",
        trade=case2_trade,
        instrument=mes,
        equity=equity,
        config=config
    )

    # --------------------------------------------------------
    # CASE 3: MINIMUM SIZE TOO RISKY
    # --------------------------------------------------------
    # Here we deliberately create a case where even 1 contract
    # would exceed the allowed risk budget.
    #
    # ES point value = $50
    # Stop distance = 10 points
    # Per-contract risk = $500
    # Risk budget = $250
    # So even 1 contract is too risky -> final size = 0
    # --------------------------------------------------------
    es = InstrumentSpec(symbol="ES", point_value=50.0, min_qty=1, qty_step=1, max_qty=10)
    case3_trade = TradeIdea(
        symbol="ES",
        direction=Direction.SHORT,
        entry_price=5100.00,
        stop_price=5110.00,
        target_price=5070.00,
        setup_name="es_expensive_contract"
    )

    run_demo_case(
        case_name="CASE 3 - MINIMUM TRADABLE SIZE EXCEEDS RISK BUDGET",
        trade=case3_trade,
        instrument=es,
        equity=equity,
        config=config
    )


if __name__ == "__main__":
    main()