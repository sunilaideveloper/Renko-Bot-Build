from dataclasses import dataclass, asdict
from enum import Enum
from typing import Optional, List


# ============================================================
# LESSON 1 - RISK LAYER FLOW DEMO
# ------------------------------------------------------------
# PURPOSE
# This file is NOT the full risk engine.
# It is a teaching file for Lesson 1 of Module 6.
#
# Its job is to demonstrate the ARCHITECTURE FLOW:
#
# Strategy -> Risk -> Execution
#
# The student should understand:
# 1. A strategy signal is only proposed trade intent
# 2. The risk layer decides whether that proposed trade is allowed
# 3. Execution should only receive approved actions
#
# We deliberately keep the logic simple here because:
# - full sizing maths belongs in Lesson 2
# - full veto logic belongs in Lesson 3
# - advanced risk controls belong later in Module 6
# ============================================================


# ============================================================
# ENUMS
# ------------------------------------------------------------
# We define clear status labels so the output is readable.
# The whole point of the risk layer is to emit a clean verdict,
# not silent magic.
# ============================================================

class Direction(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


class RiskStatus(str, Enum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    BLOCKED_BY_LIMIT = "BLOCKED_BY_LIMIT"


# ============================================================
# DATA OBJECTS
# ------------------------------------------------------------
# We use dataclasses because they make the flow much clearer.
# Each layer should receive structured objects rather than
# loose dictionaries full of random keys.
# ============================================================

@dataclass
class StrategySignal:
    """
    This is the OUTPUT of the strategy layer.

    It does NOT mean a trade has happened.
    It only means the strategy wants to trade.

    The strategy is expressing intent:
    - symbol
    - direction
    - entry price
    - stop price
    - target price

    The risk layer will inspect this proposed trade.
    """
    symbol: str
    direction: Direction
    entry_price: float
    stop_price: float
    target_price: float
    setup_name: str


@dataclass
class AccountState:
    """
    This is a simplified view of the account state.

    In later lessons this will become much richer.
    For Lesson 1, we only need enough state to demonstrate
    that the account itself can block a trade.

    daily_loss_limit_hit:
        True means the account should not open new trades
        right now, even if the strategy sees opportunity.
    """
    equity: float
    daily_loss_limit_hit: bool = False


@dataclass
class RiskVerdict:
    """
    This is the OUTPUT of the risk layer.

    This object is what execution should receive.
    It tells the rest of the bot whether the proposed trade
    is approved or blocked, and WHY.

    approved:
        True means execution may proceed
        False means do not trade

    status:
        Human-readable risk decision

    reason:
        Plain-English explanation of why the verdict was reached
    """
    approved: bool
    status: RiskStatus
    reason: str
    signal: StrategySignal


@dataclass
class ExecutionResult:
    """
    This is the OUTPUT of the execution layer.

    In this teaching demo we keep execution simple.
    If risk approves the trade, execution 'submits' it.
    If risk does not approve it, execution does nothing.
    """
    executed: bool
    message: str
    signal: Optional[StrategySignal] = None


# ============================================================
# STRATEGY LAYER
# ------------------------------------------------------------
# This function simulates a strategy signal.
#
# IMPORTANT:
# The strategy layer is NOT placing a trade.
# It is only returning a proposed trade idea.
# ============================================================

def create_strategy_signal(
    symbol: str,
    direction: Direction,
    entry_price: float,
    stop_price: float,
    target_price: float,
    setup_name: str
) -> StrategySignal:
    """
    Build a strategy signal object.

    This represents the strategy saying:
    'I want to take this trade.'
    """
    return StrategySignal(
        symbol=symbol,
        direction=direction,
        entry_price=entry_price,
        stop_price=stop_price,
        target_price=target_price,
        setup_name=setup_name
    )


# ============================================================
# RISK LAYER
# ------------------------------------------------------------
# This is the key teaching function in Lesson 1.
#
# It demonstrates that:
# - the signal is checked before execution
# - risk can reject structurally broken trades
# - risk can block trading because of account conditions
#
# NOTE:
# We are deliberately NOT doing position sizing here.
# That belongs in Lesson 2.
# ============================================================

def evaluate_signal_for_risk(signal: StrategySignal, account_state: AccountState) -> RiskVerdict:
    """
    Evaluate whether a strategy signal is allowed to proceed.

    Lesson 1 checks only two things:

    1. Is the proposed trade structurally valid?
       - For LONG: stop should be below entry
       - For SHORT: stop should be above entry

    2. Is the account currently allowed to trade?
       - If daily loss limit is hit, block new trades

    This is enough to prove the architecture:
    Strategy -> Risk Verdict -> Execution
    """

    # --------------------------------------------------------
    # CHECK 1: ACCOUNT-LEVEL BLOCK
    # --------------------------------------------------------
    # Even if the setup is fine, the ACCOUNT may still say no.
    # This demonstrates that risk is not just about the chart.
    # --------------------------------------------------------
    if account_state.daily_loss_limit_hit:
        return RiskVerdict(
            approved=False,
            status=RiskStatus.BLOCKED_BY_LIMIT,
            reason="Account daily loss limit has been hit. No new trades are allowed.",
            signal=signal
        )

    # --------------------------------------------------------
    # CHECK 2: STRUCTURAL VALIDITY OF THE TRADE
    # --------------------------------------------------------
    # A LONG trade with a stop above entry makes no sense.
    # A SHORT trade with a stop below entry makes no sense.
    #
    # This demonstrates that the risk layer can reject a trade
    # before execution ever sees it.
    # --------------------------------------------------------
    if signal.direction == Direction.LONG:
        if signal.stop_price >= signal.entry_price:
            return RiskVerdict(
                approved=False,
                status=RiskStatus.REJECTED,
                reason="Invalid LONG structure: stop must be below entry.",
                signal=signal
            )

    elif signal.direction == Direction.SHORT:
        if signal.stop_price <= signal.entry_price:
            return RiskVerdict(
                approved=False,
                status=RiskStatus.REJECTED,
                reason="Invalid SHORT structure: stop must be above entry.",
                signal=signal
            )

    # --------------------------------------------------------
    # IF WE REACH THIS POINT:
    # - the account is allowed to trade
    # - the proposed trade structure is valid
    #
    # So the risk layer APPROVES the signal to move forward.
    # --------------------------------------------------------
    return RiskVerdict(
        approved=True,
        status=RiskStatus.APPROVED,
        reason="Signal structure is valid and account is allowed to trade.",
        signal=signal
    )


# ============================================================
# EXECUTION LAYER
# ------------------------------------------------------------
# Execution should NOT be deciding whether the trade is valid.
# That should already have been resolved by risk.
#
# Execution's job here is simple:
# - if approved, submit the action
# - if not approved, do nothing
# ============================================================

def execute_approved_signal(risk_verdict: RiskVerdict) -> ExecutionResult:
    """
    Simulate execution behaviour.

    This function proves the architecture principle:
    execution acts only on approved decisions.
    """
    if not risk_verdict.approved:
        return ExecutionResult(
            executed=False,
            message=f"No action taken. Risk status = {risk_verdict.status.value}. Reason: {risk_verdict.reason}",
            signal=None
        )

    return ExecutionResult(
        executed=True,
        message=(
            f"Order submitted for {risk_verdict.signal.symbol} "
            f"({risk_verdict.signal.direction.value}) at entry {risk_verdict.signal.entry_price:.2f}"
        ),
        signal=risk_verdict.signal
    )


# ============================================================
# DISPLAY HELPERS
# ------------------------------------------------------------
# These helper functions make the console output clearer for
# students when they run the file.
# ============================================================

def print_separator(title: str) -> None:
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def print_signal(signal: StrategySignal) -> None:
    print("STRATEGY SIGNAL")
    for key, value in asdict(signal).items():
        print(f"{key}: {value}")


def print_risk_verdict(verdict: RiskVerdict) -> None:
    print("\nRISK VERDICT")
    print(f"approved: {verdict.approved}")
    print(f"status: {verdict.status.value}")
    print(f"reason: {verdict.reason}")


def print_execution_result(result: ExecutionResult) -> None:
    print("\nEXECUTION RESULT")
    print(f"executed: {result.executed}")
    print(f"message: {result.message}")


# ============================================================
# DEMO CASES
# ------------------------------------------------------------
# We run three small teaching cases:
#
# 1. Valid signal -> approved -> execution proceeds
# 2. Invalid signal structure -> rejected -> no execution
# 3. Daily loss block -> blocked by limit -> no execution
#
# These cases help the student SEE what the architecture means.
# ============================================================

def run_demo_case(case_name: str, signal: StrategySignal, account_state: AccountState) -> None:
    print_separator(case_name)

    # Step 1: Strategy creates a trade idea
    print_signal(signal)

    # Step 2: Risk evaluates the trade idea
    verdict = evaluate_signal_for_risk(signal, account_state)
    print_risk_verdict(verdict)

    # Step 3: Execution acts only if risk approved the signal
    execution_result = execute_approved_signal(verdict)
    print_execution_result(execution_result)


def main() -> None:
    """
    Main teaching demonstration for Lesson 1.
    """

    # --------------------------------------------------------
    # CASE 1: VALID LONG SIGNAL
    # --------------------------------------------------------
    # This should be APPROVED because:
    # - LONG stop is below entry
    # - account has NOT hit daily loss limit
    # --------------------------------------------------------
    valid_long_signal = create_strategy_signal(
        symbol="MES",
        direction=Direction.LONG,
        entry_price=5100.00,
        stop_price=5095.00,
        target_price=5112.00,
        setup_name="renko_trend_pullback"
    )

    normal_account = AccountState(
        equity=25000.0,
        daily_loss_limit_hit=False
    )

    run_demo_case(
        case_name="CASE 1 - VALID SIGNAL -> RISK APPROVES -> EXECUTION PROCEEDS",
        signal=valid_long_signal,
        account_state=normal_account
    )

    # --------------------------------------------------------
    # CASE 2: INVALID SHORT SIGNAL
    # --------------------------------------------------------
    # This should be REJECTED because:
    # - SHORT stop must be ABOVE entry
    # - here the stop is BELOW entry, so the structure is broken
    # --------------------------------------------------------
    invalid_short_signal = create_strategy_signal(
        symbol="MES",
        direction=Direction.SHORT,
        entry_price=5100.00,
        stop_price=5097.00,   # INVALID for a short trade
        target_price=5088.00,
        setup_name="renko_breakdown"
    )

    run_demo_case(
        case_name="CASE 2 - INVALID SIGNAL STRUCTURE -> RISK REJECTS -> NO EXECUTION",
        signal=invalid_short_signal,
        account_state=normal_account
    )

    # --------------------------------------------------------
    # CASE 3: ACCOUNT-LEVEL BLOCK
    # --------------------------------------------------------
    # The setup structure is valid, but the account is blocked
    # because daily loss limit has already been hit.
    #
    # This proves an important Lesson 1 idea:
    # the chart can be fine while the ACCOUNT says no.
    # --------------------------------------------------------
    valid_short_signal = create_strategy_signal(
        symbol="MES",
        direction=Direction.SHORT,
        entry_price=5100.00,
        stop_price=5105.00,
        target_price=5088.00,
        setup_name="renko_orb_break"
    )

    blocked_account = AccountState(
        equity=25000.0,
        daily_loss_limit_hit=True
    )

    run_demo_case(
        case_name="CASE 3 - ACCOUNT BLOCKED -> RISK BLOCKS -> NO EXECUTION",
        signal=valid_short_signal,
        account_state=blocked_account
    )


if __name__ == "__main__":
    main()