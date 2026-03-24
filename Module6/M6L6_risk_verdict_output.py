from dataclasses import dataclass, asdict
from enum import Enum
from typing import List, Optional


# ============================================================
# MODULE 6 - LESSON 6
# BUILD THE RISK VERDICT OUTPUT
# ------------------------------------------------------------
# PURPOSE
# This teaching file demonstrates how the risk layer should
# emit one clean, auditable decision object rather than a pile
# of scattered flags and silent magic.
#
# This file assumes earlier lessons have already produced:
# - a proposed trade
# - a requested size
# - a requested money risk
# - optional structural rejection reasons
# - optional account-limit block reasons
# - optional exposure block reasons
# - optional size reductions
#
# Lesson 6 packages all of that into one final verdict object.
# ============================================================


# ============================================================
# ENUMS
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


# ============================================================
# DATA OBJECTS
# ============================================================

@dataclass
class TradeIntent:
    """
    Proposed trade coming out of strategy / validated trade logic.

    This is NOT the final risk verdict.
    It is the proposed action that risk is evaluating and then
    packaging into a final decision.
    """
    symbol: str
    direction: Direction
    entry_price: float
    setup_name: str


@dataclass
class RiskInputs:
    """
    Structured risk inputs assembled from earlier stages.

    requested_units:
        The size the sizing engine originally wanted to take.

    final_units:
        The size left after any reductions.

    requested_risk_money:
        The intended stop-based money risk before any clipping.

    final_risk_money:
        The actual stop-based money risk after clipping.

    risk_budget_money:
        The budget the risk layer was trying to respect.

    structural_reasons:
        Reasons why the trade itself may be unacceptable.

    limit_reasons:
        Reasons why account-level rules may block the trade
        (daily loss, drawdown, etc.).

    exposure_reasons:
        Reasons why portfolio-level rules may block the trade
        (too much open risk, symbol concentration, etc.).

    notes:
        Explanatory notes that do NOT by themselves imply failure.
    """
    requested_units: int
    final_units: int
    requested_risk_money: float
    final_risk_money: float
    risk_budget_money: float

    structural_reasons: List[str]
    limit_reasons: List[str]
    exposure_reasons: List[str]
    notes: List[str]

    current_total_open_risk_money: float = 0.0
    projected_total_open_risk_money: float = 0.0
    total_open_risk_limit_money: float = 0.0

    current_symbol_open_risk_money: float = 0.0
    projected_symbol_open_risk_money: float = 0.0
    symbol_open_risk_limit_money: float = 0.0


@dataclass
class RiskVerdict:
    """
    Final risk verdict object.

    This is what should be passed forward to execution and logs.
    """
    status: RiskVerdictStatus
    approved: bool
    execution_allowed: bool

    reasons: List[str]
    notes: List[str]
    summary: str

    requested_units: int
    final_units: int

    requested_risk_money: float
    final_risk_money: float
    risk_budget_money: float

    size_reduced: bool
    risk_reduced: bool

    current_total_open_risk_money: float
    projected_total_open_risk_money: float
    total_open_risk_limit_money: float

    current_symbol_open_risk_money: float
    projected_symbol_open_risk_money: float
    symbol_open_risk_limit_money: float

    trade_intent: TradeIntent


# ============================================================
# VERDICT BUILDER
# ------------------------------------------------------------
# This is the core Lesson 6 logic.
#
# Decision hierarchy:
# 1. Structural rejection
# 2. Hard account-level block
# 3. Exposure block
# 4. Reduced size
# 5. Full approval
#
# This order keeps the final classification unambiguous.
# ============================================================

def build_risk_verdict(
    trade_intent: TradeIntent,
    risk_inputs: RiskInputs
) -> RiskVerdict:
    """
    Package risk logic into one explicit verdict object.
    """
    reasons: List[str] = []
    notes: List[str] = list(risk_inputs.notes)

    size_reduced = risk_inputs.final_units < risk_inputs.requested_units
    risk_reduced = risk_inputs.final_risk_money < risk_inputs.requested_risk_money

    # --------------------------------------------------------
    # DECISION ORDER 1: structural rejection
    # --------------------------------------------------------
    if risk_inputs.structural_reasons:
        reasons.extend(risk_inputs.structural_reasons)

        return RiskVerdict(
            status=RiskVerdictStatus.REJECTED,
            approved=False,
            execution_allowed=False,
            reasons=reasons,
            notes=notes,
            summary=(
                f"Trade rejected. Final size = 0. "
                f"Reason: {' | '.join(risk_inputs.structural_reasons)}"
            ),
            requested_units=risk_inputs.requested_units,
            final_units=0,
            requested_risk_money=risk_inputs.requested_risk_money,
            final_risk_money=0.0,
            risk_budget_money=risk_inputs.risk_budget_money,
            size_reduced=True,
            risk_reduced=True,
            current_total_open_risk_money=risk_inputs.current_total_open_risk_money,
            projected_total_open_risk_money=risk_inputs.current_total_open_risk_money,
            total_open_risk_limit_money=risk_inputs.total_open_risk_limit_money,
            current_symbol_open_risk_money=risk_inputs.current_symbol_open_risk_money,
            projected_symbol_open_risk_money=risk_inputs.current_symbol_open_risk_money,
            symbol_open_risk_limit_money=risk_inputs.symbol_open_risk_limit_money,
            trade_intent=trade_intent
        )

    # --------------------------------------------------------
    # DECISION ORDER 2: hard account limit block
    # --------------------------------------------------------
    if risk_inputs.limit_reasons:
        reasons.extend(risk_inputs.limit_reasons)

        return RiskVerdict(
            status=RiskVerdictStatus.BLOCKED_BY_LIMIT,
            approved=False,
            execution_allowed=False,
            reasons=reasons,
            notes=notes,
            summary=(
                f"Trade blocked by account limit. Final size = 0. "
                f"Reason: {' | '.join(risk_inputs.limit_reasons)}"
            ),
            requested_units=risk_inputs.requested_units,
            final_units=0,
            requested_risk_money=risk_inputs.requested_risk_money,
            final_risk_money=0.0,
            risk_budget_money=risk_inputs.risk_budget_money,
            size_reduced=True,
            risk_reduced=True,
            current_total_open_risk_money=risk_inputs.current_total_open_risk_money,
            projected_total_open_risk_money=risk_inputs.current_total_open_risk_money,
            total_open_risk_limit_money=risk_inputs.total_open_risk_limit_money,
            current_symbol_open_risk_money=risk_inputs.current_symbol_open_risk_money,
            projected_symbol_open_risk_money=risk_inputs.current_symbol_open_risk_money,
            symbol_open_risk_limit_money=risk_inputs.symbol_open_risk_limit_money,
            trade_intent=trade_intent
        )

    # --------------------------------------------------------
    # DECISION ORDER 3: exposure block
    # --------------------------------------------------------
    if risk_inputs.exposure_reasons:
        reasons.extend(risk_inputs.exposure_reasons)

        return RiskVerdict(
            status=RiskVerdictStatus.BLOCKED_BY_EXPOSURE,
            approved=False,
            execution_allowed=False,
            reasons=reasons,
            notes=notes,
            summary=(
                f"Trade blocked by exposure. Final size = 0. "
                f"Reason: {' | '.join(risk_inputs.exposure_reasons)}"
            ),
            requested_units=risk_inputs.requested_units,
            final_units=0,
            requested_risk_money=risk_inputs.requested_risk_money,
            final_risk_money=0.0,
            risk_budget_money=risk_inputs.risk_budget_money,
            size_reduced=True,
            risk_reduced=True,
            current_total_open_risk_money=risk_inputs.current_total_open_risk_money,
            projected_total_open_risk_money=risk_inputs.current_total_open_risk_money,
            total_open_risk_limit_money=risk_inputs.total_open_risk_limit_money,
            current_symbol_open_risk_money=risk_inputs.current_symbol_open_risk_money,
            projected_symbol_open_risk_money=risk_inputs.current_symbol_open_risk_money,
            symbol_open_risk_limit_money=risk_inputs.symbol_open_risk_limit_money,
            trade_intent=trade_intent
        )

    # --------------------------------------------------------
    # DECISION ORDER 4: reduced size
    # --------------------------------------------------------
    if risk_inputs.final_units <= 0:
        # Defensive fallback:
        # if no explicit block reason exists but no size remains,
        # we still reject because the trade cannot be expressed.
        reasons.append("Trade has no tradable size remaining after risk processing.")

        return RiskVerdict(
            status=RiskVerdictStatus.REJECTED,
            approved=False,
            execution_allowed=False,
            reasons=reasons,
            notes=notes,
            summary="Trade rejected. Final size = 0 because no tradable size remained.",
            requested_units=risk_inputs.requested_units,
            final_units=0,
            requested_risk_money=risk_inputs.requested_risk_money,
            final_risk_money=0.0,
            risk_budget_money=risk_inputs.risk_budget_money,
            size_reduced=True,
            risk_reduced=True,
            current_total_open_risk_money=risk_inputs.current_total_open_risk_money,
            projected_total_open_risk_money=risk_inputs.current_total_open_risk_money,
            total_open_risk_limit_money=risk_inputs.total_open_risk_limit_money,
            current_symbol_open_risk_money=risk_inputs.current_symbol_open_risk_money,
            projected_symbol_open_risk_money=risk_inputs.current_symbol_open_risk_money,
            symbol_open_risk_limit_money=risk_inputs.symbol_open_risk_limit_money,
            trade_intent=trade_intent
        )

    if size_reduced or risk_reduced:
        notes.append("Trade remains allowed, but expression was clipped by the risk layer.")

        return RiskVerdict(
            status=RiskVerdictStatus.REDUCED_SIZE,
            approved=True,
            execution_allowed=True,
            reasons=reasons,
            notes=notes,
            summary=(
                f"Trade approved with reduced size. Requested {risk_inputs.requested_units}, "
                f"final {risk_inputs.final_units}. Final risk = ${risk_inputs.final_risk_money:.2f}."
            ),
            requested_units=risk_inputs.requested_units,
            final_units=risk_inputs.final_units,
            requested_risk_money=risk_inputs.requested_risk_money,
            final_risk_money=risk_inputs.final_risk_money,
            risk_budget_money=risk_inputs.risk_budget_money,
            size_reduced=size_reduced,
            risk_reduced=risk_reduced,
            current_total_open_risk_money=risk_inputs.current_total_open_risk_money,
            projected_total_open_risk_money=risk_inputs.projected_total_open_risk_money,
            total_open_risk_limit_money=risk_inputs.total_open_risk_limit_money,
            current_symbol_open_risk_money=risk_inputs.current_symbol_open_risk_money,
            projected_symbol_open_risk_money=risk_inputs.projected_symbol_open_risk_money,
            symbol_open_risk_limit_money=risk_inputs.symbol_open_risk_limit_money,
            trade_intent=trade_intent
        )

    # --------------------------------------------------------
    # DECISION ORDER 5: full approval
    # --------------------------------------------------------
    return RiskVerdict(
        status=RiskVerdictStatus.APPROVED,
        approved=True,
        execution_allowed=True,
        reasons=reasons,
        notes=notes,
        summary=(
            f"Trade approved as proposed. Final size = {risk_inputs.final_units}. "
            f"Final risk = ${risk_inputs.final_risk_money:.2f}."
        ),
        requested_units=risk_inputs.requested_units,
        final_units=risk_inputs.final_units,
        requested_risk_money=risk_inputs.requested_risk_money,
        final_risk_money=risk_inputs.final_risk_money,
        risk_budget_money=risk_inputs.risk_budget_money,
        size_reduced=False,
        risk_reduced=False,
        current_total_open_risk_money=risk_inputs.current_total_open_risk_money,
        projected_total_open_risk_money=risk_inputs.projected_total_open_risk_money,
        total_open_risk_limit_money=risk_inputs.total_open_risk_limit_money,
        current_symbol_open_risk_money=risk_inputs.current_symbol_open_risk_money,
        projected_symbol_open_risk_money=risk_inputs.projected_symbol_open_risk_money,
        symbol_open_risk_limit_money=risk_inputs.symbol_open_risk_limit_money,
        trade_intent=trade_intent
    )


# ============================================================
# DISPLAY HELPERS
# ------------------------------------------------------------
# These keep the output readable for students.
# ============================================================

def print_separator(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_trade_intent(trade_intent: TradeIntent) -> None:
    print("TRADE INTENT")
    for key, value in asdict(trade_intent).items():
        print(f"{key}: {value}")


def print_risk_inputs(risk_inputs: RiskInputs) -> None:
    print("\nRISK INPUTS")
    for key, value in asdict(risk_inputs).items():
        print(f"{key}: {value}")


def print_risk_verdict(verdict: RiskVerdict) -> None:
    print("\nRISK VERDICT")
    print(f"status: {verdict.status.value}")
    print(f"approved: {verdict.approved}")
    print(f"execution_allowed: {verdict.execution_allowed}")
    print(f"summary: {verdict.summary}")

    print("\nSIZE / RISK")
    print(f"requested_units: {verdict.requested_units}")
    print(f"final_units: {verdict.final_units}")
    print(f"requested_risk_money: ${verdict.requested_risk_money:.2f}")
    print(f"final_risk_money: ${verdict.final_risk_money:.2f}")
    print(f"risk_budget_money: ${verdict.risk_budget_money:.2f}")
    print(f"size_reduced: {verdict.size_reduced}")
    print(f"risk_reduced: {verdict.risk_reduced}")

    print("\nEXPOSURE CONTEXT")
    print(f"current_total_open_risk_money: ${verdict.current_total_open_risk_money:.2f}")
    print(f"projected_total_open_risk_money: ${verdict.projected_total_open_risk_money:.2f}")
    print(f"total_open_risk_limit_money: ${verdict.total_open_risk_limit_money:.2f}")
    print(f"current_symbol_open_risk_money: ${verdict.current_symbol_open_risk_money:.2f}")
    print(f"projected_symbol_open_risk_money: ${verdict.projected_symbol_open_risk_money:.2f}")
    print(f"symbol_open_risk_limit_money: ${verdict.symbol_open_risk_limit_money:.2f}")

    print("\nREASONS")
    if verdict.reasons:
        for reason in verdict.reasons:
            print(f"- {reason}")
    else:
        print("- None")

    print("\nNOTES")
    if verdict.notes:
        for note in verdict.notes:
            print(f"- {note}")
    else:
        print("- None")


# ============================================================
# DEMO CASES
# ------------------------------------------------------------
# We include five clinical cases matching the lesson:
# 1. APPROVED
# 2. REJECTED
# 3. REDUCED_SIZE
# 4. BLOCKED_BY_LIMIT
# 5. BLOCKED_BY_EXPOSURE
# ============================================================

def run_demo_case(title: str, trade_intent: TradeIntent, risk_inputs: RiskInputs) -> None:
    print_separator(title)
    print_trade_intent(trade_intent)
    print_risk_inputs(risk_inputs)
    verdict = build_risk_verdict(trade_intent, risk_inputs)
    print_risk_verdict(verdict)


def main() -> None:
    base_trade = TradeIntent(
        symbol="MES",
        direction=Direction.LONG,
        entry_price=5100.00,
        setup_name="renko_pullback_continuation"
    )

    # --------------------------------------------------------
    # CASE 1 - APPROVED
    # The trade is accepted exactly as proposed.
    # --------------------------------------------------------
    case1 = RiskInputs(
        requested_units=4,
        final_units=4,
        requested_risk_money=200.0,
        final_risk_money=200.0,
        risk_budget_money=250.0,
        structural_reasons=[],
        limit_reasons=[],
        exposure_reasons=[],
        notes=["All risk checks passed cleanly."],
        current_total_open_risk_money=180.0,
        projected_total_open_risk_money=380.0,
        total_open_risk_limit_money=750.0,
        current_symbol_open_risk_money=0.0,
        projected_symbol_open_risk_money=200.0,
        symbol_open_risk_limit_money=375.0
    )

    run_demo_case("CASE 1 - APPROVED", base_trade, case1)

    # --------------------------------------------------------
    # CASE 2 - REJECTED
    # The trade itself is unacceptable.
    # --------------------------------------------------------
    case2 = RiskInputs(
        requested_units=4,
        final_units=4,
        requested_risk_money=200.0,
        final_risk_money=200.0,
        risk_budget_money=250.0,
        structural_reasons=["Invalid LONG structure: stop must be below entry."],
        limit_reasons=[],
        exposure_reasons=[],
        notes=["Trade-level structure check failed before execution permission."],
        current_total_open_risk_money=180.0,
        projected_total_open_risk_money=380.0,
        total_open_risk_limit_money=750.0,
        current_symbol_open_risk_money=0.0,
        projected_symbol_open_risk_money=200.0,
        symbol_open_risk_limit_money=375.0
    )

    run_demo_case("CASE 2 - REJECTED", base_trade, case2)

    # --------------------------------------------------------
    # CASE 3 - REDUCED_SIZE
    # The trade is allowed, but clipped smaller than requested.
    # --------------------------------------------------------
    case3 = RiskInputs(
        requested_units=4,
        final_units=2,
        requested_risk_money=200.0,
        final_risk_money=100.0,
        risk_budget_money=250.0,
        structural_reasons=[],
        limit_reasons=[],
        exposure_reasons=[],
        notes=["Portfolio remaining-risk cap clipped the position size."],
        current_total_open_risk_money=620.0,
        projected_total_open_risk_money=720.0,
        total_open_risk_limit_money=750.0,
        current_symbol_open_risk_money=120.0,
        projected_symbol_open_risk_money=220.0,
        symbol_open_risk_limit_money=375.0
    )

    run_demo_case("CASE 3 - REDUCED_SIZE", base_trade, case3)

    # --------------------------------------------------------
    # CASE 4 - BLOCKED_BY_LIMIT
    # The account is not allowed to take more trades.
    # --------------------------------------------------------
    case4 = RiskInputs(
        requested_units=4,
        final_units=4,
        requested_risk_money=200.0,
        final_risk_money=200.0,
        risk_budget_money=250.0,
        structural_reasons=[],
        limit_reasons=["Daily loss limit breached: $550.00 >= $500.00"],
        exposure_reasons=[],
        notes=["Account-level hard stop is active."],
        current_total_open_risk_money=0.0,
        projected_total_open_risk_money=200.0,
        total_open_risk_limit_money=750.0,
        current_symbol_open_risk_money=0.0,
        projected_symbol_open_risk_money=200.0,
        symbol_open_risk_limit_money=375.0
    )

    run_demo_case("CASE 4 - BLOCKED_BY_LIMIT", base_trade, case4)

    # --------------------------------------------------------
    # CASE 5 - BLOCKED_BY_EXPOSURE
    # The account may trade in principle, but the portfolio
    # is already too loaded.
    # --------------------------------------------------------
    case5 = RiskInputs(
        requested_units=4,
        final_units=4,
        requested_risk_money=200.0,
        final_risk_money=200.0,
        risk_budget_money=250.0,
        structural_reasons=[],
        limit_reasons=[],
        exposure_reasons=["Max total open risk breached: projected $820.00 > allowed $750.00"],
        notes=["Exposure block fired after sizing but before execution."],
        current_total_open_risk_money=620.0,
        projected_total_open_risk_money=820.0,
        total_open_risk_limit_money=750.0,
        current_symbol_open_risk_money=120.0,
        projected_symbol_open_risk_money=320.0,
        symbol_open_risk_limit_money=375.0
    )

    run_demo_case("CASE 5 - BLOCKED_BY_EXPOSURE", base_trade, case5)


if __name__ == "__main__":
    main()