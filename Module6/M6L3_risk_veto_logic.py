from dataclasses import dataclass, asdict
from enum import Enum
from typing import List, Optional


# ============================================================
# MODULE 6 - LESSON 3
# RISK VETO LOGIC
# ------------------------------------------------------------
# PURPOSE
# This teaching file demonstrates how the risk layer can BLOCK
# a trade even after the strategy has proposed it and after
# position sizing has already produced a valid quantity.
#
# In other words:
#
# Strategy -> proposes a trade
# Sizing   -> says the trade can be this large
# Veto     -> decides whether the account is allowed to carry it
#
# This file focuses on account-level and portfolio-level control.
#
# It does NOT re-teach full stop-distance sizing from Lesson 2.
# Instead, it assumes we already have a proposed trade with:
# - symbol
# - direction
# - proposed units
# - projected risk in money terms
#
# LESSON 3 RULES IMPLEMENTED
# 1. Max daily loss
# 2. Max drawdown
# 3. Max concurrent positions
# 4. Max total open risk
# 5. Max symbol concentration
# 6. Duplicate / conflicting signal blocking rules
# ============================================================


# ============================================================
# ENUMS
# ============================================================

class Direction(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


class VetoStatus(str, Enum):
    APPROVED = "APPROVED"
    BLOCKED_BY_LIMIT = "BLOCKED_BY_LIMIT"
    BLOCKED_BY_EXPOSURE = "BLOCKED_BY_EXPOSURE"
    BLOCKED_BY_RULE = "BLOCKED_BY_RULE"


# ============================================================
# DATA OBJECTS
# ============================================================

@dataclass
class ProposedTrade:
    """
    A trade that has already passed basic strategy logic and has
    already been sized.

    proposed_risk_money:
        The projected money loss if this trade is taken and its
        stop is hit.

    notional_exposure_money:
        A simple exposure estimate for teaching purposes.
        This is NOT used as the main reference veto metric here,
        but we include it because it helps students understand
        that "risk" and "gross exposure" are related but not
        identical concepts.
    """
    symbol: str
    direction: Direction
    proposed_units: int
    proposed_risk_money: float
    notional_exposure_money: float
    setup_name: str


@dataclass
class OpenPosition:
    """
    Existing open position already on the book.

    open_risk_money:
        Current stop-based risk still live in this position.

    notional_exposure_money:
        Approximate gross exposure carried by this position.
    """
    symbol: str
    direction: Direction
    units: int
    open_risk_money: float
    notional_exposure_money: float
    source_setup: str


@dataclass
class AccountState:
    """
    Snapshot of account state used by the veto layer.

    day_start_equity:
        Used to measure daily loss against the start of the day.

    current_equity:
        Used for current capital state.

    peak_equity:
        Used to measure drawdown from the account high-water mark.

    realised_pnl_today:
        Closed P&L for the day.
        Negative values mean the day is down.

    open_positions:
        Existing positions already carried by the account.
    """
    day_start_equity: float
    current_equity: float
    peak_equity: float
    realised_pnl_today: float
    open_positions: List[OpenPosition]


@dataclass
class VetoConfig:
    """
    Reference veto settings for Lesson 3.

    max_daily_loss_fraction:
        Example: 0.02 = 2% daily loss cap measured against
        day_start_equity.

    max_drawdown_fraction:
        Example: 0.08 = 8% max drawdown from peak equity.

    max_open_positions:
        Hard cap on how many simultaneous positions the account
        may carry.

    max_total_open_risk_fraction:
        Max total stop-based risk as a fraction of current equity.

    max_symbol_open_risk_fraction:
        Max stop-based risk concentrated in one symbol as a
        fraction of current equity.

    block_duplicate_symbol_direction:
        Block a new signal if the same symbol and direction
        already exists in open positions.

    block_opposite_symbol_direction:
        Block a new signal if the opposite direction is already
        open in the same symbol.
    """
    max_daily_loss_fraction: float
    max_drawdown_fraction: float
    max_open_positions: int
    max_total_open_risk_fraction: float
    max_symbol_open_risk_fraction: float
    block_duplicate_symbol_direction: bool = True
    block_opposite_symbol_direction: bool = True


@dataclass
class VetoVerdict:
    """
    Full output of the veto layer.

    The goal is to make the decision auditable and easy to explain.
    """
    approved: bool
    status: VetoStatus
    reasons: List[str]
    summary: str

    daily_loss_money: float
    daily_loss_limit_money: float

    drawdown_money: float
    drawdown_fraction: float
    drawdown_limit_fraction: float

    current_open_positions: int
    projected_open_positions: int
    max_open_positions: int

    current_total_open_risk_money: float
    projected_total_open_risk_money: float
    total_open_risk_limit_money: float

    current_symbol_open_risk_money: float
    projected_symbol_open_risk_money: float
    symbol_open_risk_limit_money: float

    current_total_notional_exposure_money: float
    projected_total_notional_exposure_money: float


# ============================================================
# HELPER FUNCTIONS - ACCOUNT STATE CALCULATIONS
# ============================================================

def calculate_daily_loss_money(account_state: AccountState) -> float:
    """
    Return today's realised loss as a positive number.
    If the day is flat or profitable, this returns 0.
    """
    return max(0.0, -account_state.realised_pnl_today)


def calculate_daily_loss_limit_money(account_state: AccountState, config: VetoConfig) -> float:
    """
    Daily loss cap measured against day-start equity.
    """
    return account_state.day_start_equity * config.max_daily_loss_fraction


def calculate_drawdown_money(account_state: AccountState) -> float:
    """
    Peak-to-current drawdown in money terms.
    """
    return max(0.0, account_state.peak_equity - account_state.current_equity)


def calculate_drawdown_fraction(account_state: AccountState) -> float:
    """
    Peak-to-current drawdown as a fraction of peak equity.
    """
    if account_state.peak_equity <= 0:
        return 0.0
    return calculate_drawdown_money(account_state) / account_state.peak_equity


def calculate_current_total_open_risk_money(account_state: AccountState) -> float:
    """
    Sum of stop-based risk currently live across open positions.
    """
    return sum(pos.open_risk_money for pos in account_state.open_positions)


def calculate_current_total_notional_exposure_money(account_state: AccountState) -> float:
    """
    Sum of gross notional exposure already live in the account.
    """
    return sum(abs(pos.notional_exposure_money) for pos in account_state.open_positions)


def calculate_current_symbol_open_risk_money(account_state: AccountState, symbol: str) -> float:
    """
    Sum of stop-based risk currently live in one symbol.
    """
    return sum(pos.open_risk_money for pos in account_state.open_positions if pos.symbol == symbol)


def count_open_positions(account_state: AccountState) -> int:
    """
    Number of currently open positions.
    """
    return len(account_state.open_positions)


# ============================================================
# HELPER FUNCTIONS - SIGNAL BLOCKING RULES
# ============================================================

def has_duplicate_symbol_direction(account_state: AccountState, candidate: ProposedTrade) -> bool:
    """
    True if the same symbol and same direction already exists.
    """
    return any(
        pos.symbol == candidate.symbol and pos.direction == candidate.direction
        for pos in account_state.open_positions
    )


def has_opposite_symbol_direction(account_state: AccountState, candidate: ProposedTrade) -> bool:
    """
    True if the same symbol but opposite direction already exists.
    """
    return any(
        pos.symbol == candidate.symbol and pos.direction != candidate.direction
        for pos in account_state.open_positions
    )


# ============================================================
# CORE VETO ENGINE
# ------------------------------------------------------------
# This is the main teaching function for Lesson 3.
# It consumes a proposed trade and decides whether the account
# is allowed to carry it.
# ============================================================

def evaluate_trade_vetoes(
    candidate: ProposedTrade,
    account_state: AccountState,
    config: VetoConfig
) -> VetoVerdict:
    """
    Evaluate account-level and portfolio-level veto rules.

    Decision order used here:
    1. Signal blocking rules
    2. Daily loss check
    3. Drawdown check
    4. Max open positions check
    5. Max total open risk check
    6. Max symbol concentration check

    We collect every reason that fails so the student can see
    the entire decision picture, not just the first failure.
    """
    reasons: List[str] = []

    # --------------------------------------------------------
    # Snapshot current state
    # --------------------------------------------------------
    daily_loss_money = calculate_daily_loss_money(account_state)
    daily_loss_limit_money = calculate_daily_loss_limit_money(account_state, config)

    drawdown_money = calculate_drawdown_money(account_state)
    drawdown_fraction = calculate_drawdown_fraction(account_state)

    current_open_positions = count_open_positions(account_state)
    projected_open_positions = current_open_positions + 1

    current_total_open_risk_money = calculate_current_total_open_risk_money(account_state)
    projected_total_open_risk_money = current_total_open_risk_money + candidate.proposed_risk_money
    total_open_risk_limit_money = account_state.current_equity * config.max_total_open_risk_fraction

    current_symbol_open_risk_money = calculate_current_symbol_open_risk_money(account_state, candidate.symbol)
    projected_symbol_open_risk_money = current_symbol_open_risk_money + candidate.proposed_risk_money
    symbol_open_risk_limit_money = account_state.current_equity * config.max_symbol_open_risk_fraction

    current_total_notional_exposure_money = calculate_current_total_notional_exposure_money(account_state)
    projected_total_notional_exposure_money = (
        current_total_notional_exposure_money + abs(candidate.notional_exposure_money)
    )

    # --------------------------------------------------------
    # RULE 1: Duplicate / conflicting signal rules
    # --------------------------------------------------------
    if config.block_duplicate_symbol_direction and has_duplicate_symbol_direction(account_state, candidate):
        reasons.append(
            "Duplicate signal blocked: same symbol and same direction already open."
        )

    if config.block_opposite_symbol_direction and has_opposite_symbol_direction(account_state, candidate):
        reasons.append(
            "Conflicting signal blocked: opposite direction already open in the same symbol."
        )

    # --------------------------------------------------------
    # RULE 2: Max daily loss
    # --------------------------------------------------------
    if daily_loss_money >= daily_loss_limit_money:
        reasons.append(
            f"Daily loss limit breached: ${daily_loss_money:.2f} >= ${daily_loss_limit_money:.2f}"
        )

    # --------------------------------------------------------
    # RULE 3: Max drawdown
    # --------------------------------------------------------
    if drawdown_fraction >= config.max_drawdown_fraction:
        reasons.append(
            f"Drawdown limit breached: {drawdown_fraction:.2%} >= {config.max_drawdown_fraction:.2%}"
        )

    # --------------------------------------------------------
    # RULE 4: Max concurrent open positions
    # --------------------------------------------------------
    if projected_open_positions > config.max_open_positions:
        reasons.append(
            f"Max open positions breached: projected {projected_open_positions} > allowed {config.max_open_positions}"
        )

    # --------------------------------------------------------
    # RULE 5: Max total open risk
    # --------------------------------------------------------
    if projected_total_open_risk_money > total_open_risk_limit_money:
        reasons.append(
            f"Max total open risk breached: projected ${projected_total_open_risk_money:.2f} > allowed ${total_open_risk_limit_money:.2f}"
        )

    # --------------------------------------------------------
    # RULE 6: Max symbol concentration
    # --------------------------------------------------------
    if projected_symbol_open_risk_money > symbol_open_risk_limit_money:
        reasons.append(
            f"Symbol concentration breached for {candidate.symbol}: projected ${projected_symbol_open_risk_money:.2f} > allowed ${symbol_open_risk_limit_money:.2f}"
        )

    # --------------------------------------------------------
    # STATUS CLASSIFICATION
    # --------------------------------------------------------
    # We classify the block type so the student can see whether
    # the trade failed because of:
    # - behaviour rule
    # - limit / pain control
    # - exposure / portfolio load
    # --------------------------------------------------------
    status = VetoStatus.APPROVED
    approved = True

    if reasons:
        approved = False

        if any("Duplicate signal blocked" in r or "Conflicting signal blocked" in r for r in reasons):
            status = VetoStatus.BLOCKED_BY_RULE
        elif any("Daily loss limit breached" in r or "Drawdown limit breached" in r for r in reasons):
            status = VetoStatus.BLOCKED_BY_LIMIT
        else:
            status = VetoStatus.BLOCKED_BY_EXPOSURE

    # --------------------------------------------------------
    # SUMMARY STRING
    # --------------------------------------------------------
    if approved:
        summary = (
            f"Trade approved. Projected open risk after entry = "
            f"${projected_total_open_risk_money:.2f}, projected positions = "
            f"{projected_open_positions}."
        )
    else:
        summary = "Trade blocked. " + " | ".join(reasons)

    return VetoVerdict(
        approved=approved,
        status=status,
        reasons=reasons,
        summary=summary,

        daily_loss_money=daily_loss_money,
        daily_loss_limit_money=daily_loss_limit_money,

        drawdown_money=drawdown_money,
        drawdown_fraction=drawdown_fraction,
        drawdown_limit_fraction=config.max_drawdown_fraction,

        current_open_positions=current_open_positions,
        projected_open_positions=projected_open_positions,
        max_open_positions=config.max_open_positions,

        current_total_open_risk_money=current_total_open_risk_money,
        projected_total_open_risk_money=projected_total_open_risk_money,
        total_open_risk_limit_money=total_open_risk_limit_money,

        current_symbol_open_risk_money=current_symbol_open_risk_money,
        projected_symbol_open_risk_money=projected_symbol_open_risk_money,
        symbol_open_risk_limit_money=symbol_open_risk_limit_money,

        current_total_notional_exposure_money=current_total_notional_exposure_money,
        projected_total_notional_exposure_money=projected_total_notional_exposure_money
    )


# ============================================================
# DISPLAY HELPERS
# ============================================================

def print_separator(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_candidate_trade(candidate: ProposedTrade) -> None:
    print("CANDIDATE TRADE")
    for key, value in asdict(candidate).items():
        print(f"{key}: {value}")


def print_account_state(account_state: AccountState) -> None:
    print("\nACCOUNT STATE")
    print(f"day_start_equity: {account_state.day_start_equity}")
    print(f"current_equity: {account_state.current_equity}")
    print(f"peak_equity: {account_state.peak_equity}")
    print(f"realised_pnl_today: {account_state.realised_pnl_today}")
    print(f"open_positions_count: {len(account_state.open_positions)}")

    if account_state.open_positions:
        print("\nOPEN POSITIONS")
        for idx, pos in enumerate(account_state.open_positions, start=1):
            print(f"  Position {idx}: {asdict(pos)}")


def print_veto_verdict(verdict: VetoVerdict) -> None:
    print("\nVETO VERDICT")
    print(f"approved: {verdict.approved}")
    print(f"status: {verdict.status.value}")
    print(f"summary: {verdict.summary}")

    print("\nKEY METRICS")
    print(f"daily_loss_money: ${verdict.daily_loss_money:.2f}")
    print(f"daily_loss_limit_money: ${verdict.daily_loss_limit_money:.2f}")
    print(f"drawdown_money: ${verdict.drawdown_money:.2f}")
    print(f"drawdown_fraction: {verdict.drawdown_fraction:.2%}")
    print(f"drawdown_limit_fraction: {verdict.drawdown_limit_fraction:.2%}")
    print(f"current_open_positions: {verdict.current_open_positions}")
    print(f"projected_open_positions: {verdict.projected_open_positions}")
    print(f"max_open_positions: {verdict.max_open_positions}")
    print(f"current_total_open_risk_money: ${verdict.current_total_open_risk_money:.2f}")
    print(f"projected_total_open_risk_money: ${verdict.projected_total_open_risk_money:.2f}")
    print(f"total_open_risk_limit_money: ${verdict.total_open_risk_limit_money:.2f}")
    print(f"current_symbol_open_risk_money: ${verdict.current_symbol_open_risk_money:.2f}")
    print(f"projected_symbol_open_risk_money: ${verdict.projected_symbol_open_risk_money:.2f}")
    print(f"symbol_open_risk_limit_money: ${verdict.symbol_open_risk_limit_money:.2f}")
    print(f"current_total_notional_exposure_money: ${verdict.current_total_notional_exposure_money:.2f}")
    print(f"projected_total_notional_exposure_money: ${verdict.projected_total_notional_exposure_money:.2f}")

    print("\nREASONS")
    if verdict.reasons:
        for reason in verdict.reasons:
            print(f"- {reason}")
    else:
        print("- None. Trade passed all veto checks.")


# ============================================================
# DEMO CASES
# ------------------------------------------------------------
# These examples give the student clear "why did it pass / why
# did it fail?" cases.
# ============================================================

def run_demo_case(
    title: str,
    candidate: ProposedTrade,
    account_state: AccountState,
    config: VetoConfig
) -> None:
    print_separator(title)
    print_candidate_trade(candidate)
    print_account_state(account_state)
    verdict = evaluate_trade_vetoes(candidate, account_state, config)
    print_veto_verdict(verdict)


def main() -> None:
    # --------------------------------------------------------
    # Reference config used across all cases
    # --------------------------------------------------------
    config = VetoConfig(
        max_daily_loss_fraction=0.02,       # 2% of day-start equity
        max_drawdown_fraction=0.08,         # 8% drawdown from peak
        max_open_positions=3,               # no more than 3 simultaneous positions
        max_total_open_risk_fraction=0.03,  # max 3% of current equity at stop
        max_symbol_open_risk_fraction=0.015 # max 1.5% of current equity in one symbol
    )

    # Candidate trade used in several cases
    candidate = ProposedTrade(
        symbol="MES",
        direction=Direction.LONG,
        proposed_units=4,
        proposed_risk_money=200.0,
        notional_exposure_money=20_400.0,
        setup_name="renko_pullback_continuation"
    )

    # --------------------------------------------------------
    # CASE 1: APPROVED
    # --------------------------------------------------------
    approved_state = AccountState(
        day_start_equity=25_000.0,
        current_equity=25_300.0,
        peak_equity=25_600.0,
        realised_pnl_today=150.0,
        open_positions=[
            OpenPosition(
                symbol="NQ",
                direction=Direction.SHORT,
                units=1,
                open_risk_money=180.0,
                notional_exposure_money=18_900.0,
                source_setup="trend_break"
            )
        ]
    )

    run_demo_case(
        "CASE 1 - TRADE APPROVED",
        candidate,
        approved_state,
        config
    )

    # --------------------------------------------------------
    # CASE 2: BLOCKED BY DAILY LOSS
    # --------------------------------------------------------
    daily_loss_state = AccountState(
        day_start_equity=25_000.0,
        current_equity=24_450.0,
        peak_equity=25_600.0,
        realised_pnl_today=-550.0,  # 550 loss > 500 daily cap
        open_positions=[]
    )

    run_demo_case(
        "CASE 2 - BLOCKED BY MAX DAILY LOSS",
        candidate,
        daily_loss_state,
        config
    )

    # --------------------------------------------------------
    # CASE 3: BLOCKED BY DRAWDOWN
    # --------------------------------------------------------
    drawdown_state = AccountState(
        day_start_equity=25_000.0,
        current_equity=23_000.0,
        peak_equity=25_600.0,  # drawdown = 2,600 -> > 10.15%
        realised_pnl_today=-50.0,
        open_positions=[]
    )

    run_demo_case(
        "CASE 3 - BLOCKED BY MAX DRAWDOWN",
        candidate,
        drawdown_state,
        config
    )

    # --------------------------------------------------------
    # CASE 4: BLOCKED BY TOTAL OPEN RISK / POSITION COUNT
    # --------------------------------------------------------
    exposure_state = AccountState(
        day_start_equity=25_000.0,
        current_equity=25_000.0,
        peak_equity=25_600.0,
        realised_pnl_today=0.0,
        open_positions=[
            OpenPosition("NQ", Direction.LONG, 1, 220.0, 19_000.0, "trend"),
            OpenPosition("CL", Direction.SHORT, 1, 180.0, 7_500.0, "breakdown"),
            OpenPosition("GC", Direction.LONG, 1, 210.0, 24_000.0, "pullback"),
        ]
    )

    run_demo_case(
        "CASE 4 - BLOCKED BY CONCURRENT EXPOSURE",
        candidate,
        exposure_state,
        config
    )

    # --------------------------------------------------------
    # CASE 5: BLOCKED BY SYMBOL CONCENTRATION
    # --------------------------------------------------------
    concentration_state = AccountState(
        day_start_equity=25_000.0,
        current_equity=25_000.0,
        peak_equity=25_600.0,
        realised_pnl_today=0.0,
        open_positions=[
            OpenPosition("MES", Direction.LONG, 2, 220.0, 10_200.0, "orb_break"),
            OpenPosition("NQ", Direction.SHORT, 1, 120.0, 18_000.0, "trend_break"),
        ]
    )

    run_demo_case(
        "CASE 5 - BLOCKED BY SYMBOL CONCENTRATION",
        candidate,
        concentration_state,
        config
    )

    # --------------------------------------------------------
    # CASE 6: BLOCKED BY SIGNAL RULE
    # --------------------------------------------------------
    duplicate_state = AccountState(
        day_start_equity=25_000.0,
        current_equity=25_150.0,
        peak_equity=25_600.0,
        realised_pnl_today=80.0,
        open_positions=[
            OpenPosition("MES", Direction.LONG, 1, 100.0, 5_100.0, "existing_long")
        ]
    )

    run_demo_case(
        "CASE 6 - BLOCKED BY DUPLICATE SIGNAL RULE",
        candidate,
        duplicate_state,
        config
    )


if __name__ == "__main__":
    main()