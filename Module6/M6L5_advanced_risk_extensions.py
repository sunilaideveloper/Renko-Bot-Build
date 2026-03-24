from dataclasses import dataclass, asdict
from enum import Enum
from math import floor
from typing import Optional, List


# ============================================================
# MODULE 6 - LESSON 5
# OPTIONAL ADVANCED RISK EXTENSIONS
# ------------------------------------------------------------
# PURPOSE
# This teaching file demonstrates how to extend a clean
# fixed-risk baseline with controlled advanced modifiers:
#
# 1. Volatility-aware risk scaling
# 2. Kelly-style risk haircut / cap
# 3. Regime-based aggression control
# 4. Portfolio-level remaining-risk constraint
#
# IMPORTANT
# These are OPTIONAL EXTENSIONS, not the reference core path.
# The point is to show how advanced tools can be layered on top
# of a baseline without replacing the baseline.
# ============================================================


# ============================================================
# ENUMS
# ============================================================

class Direction(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


class RegimeLabel(str, Enum):
    FAVORABLE = "FAVORABLE"
    NEUTRAL = "NEUTRAL"
    HOSTILE = "HOSTILE"


class AdvancedRiskStatus(str, Enum):
    APPROVED = "APPROVED"
    APPROVED_WITH_REDUCTION = "APPROVED_WITH_REDUCTION"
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
        Hard cap on tradable size.
    """
    symbol: str
    point_value: float
    min_qty: int = 1
    qty_step: int = 1
    max_qty: int = 100000


@dataclass
class TradeProposal:
    """
    Simplified trade proposal for Lesson 5.

    We assume the student already understands stop and
    invalidation ideas from earlier lessons. Here we focus on
    how advanced risk modifiers change the final allowed risk.

    effective_sizing_distance_points:
        The distance we intend to size from.
        In a real build this might come from:
        - stop distance
        - invalidation-aware distance
        - another validated risk distance
    """
    symbol: str
    direction: Direction
    entry_price: float
    effective_sizing_distance_points: float
    target_distance_points: Optional[float] = None
    setup_name: str = "reference_setup"


@dataclass
class EdgeEstimate:
    """
    Inputs for Kelly-style thinking.

    win_rate:
        Estimated probability of winning.

    payoff_ratio:
        Estimated average win divided by average loss.

    These are model estimates, not truths.
    """
    win_rate: float
    payoff_ratio: float


@dataclass
class VolatilitySnapshot:
    """
    Inputs for volatility-aware scaling.

    current_volatility:
        Current volatility reading.

    reference_volatility:
        A calmer / normal reference level used as a benchmark.

    Example sources in a real build:
    - ATR
    - realised volatility
    - rolling true range
    """
    current_volatility: float
    reference_volatility: float


@dataclass
class PortfolioState:
    """
    Portfolio-level context.

    current_equity:
        Current account equity.

    current_total_open_risk_money:
        Stop-based risk already live across open positions.

    max_total_open_risk_fraction:
        Hard cap on total stop-based live risk as a fraction
        of current equity.
    """
    current_equity: float
    current_total_open_risk_money: float
    max_total_open_risk_fraction: float


@dataclass
class AdvancedRiskConfig:
    """
    Advanced risk extension settings.

    base_risk_fraction:
        Baseline fixed risk fraction before advanced modifiers.

    min_risk_fraction:
        Smallest allowed final risk fraction.

    max_risk_fraction:
        Largest allowed final risk fraction after all modifiers.

    min_vol_scalar / max_vol_scalar:
        Clamp range for volatility scaling.

    regime_scalars:
        Multiplier by regime label.

    use_kelly_haircut:
        If True, Kelly is used as a conservative cap / haircut.

    kelly_fraction_multiplier:
        Fractional Kelly multiplier, e.g. 0.25 for quarter-Kelly.

    kelly_max_fraction_cap:
        Maximum risk fraction Kelly is ever allowed to suggest.

    reject_if_nonpositive_kelly:
        If Kelly estimate is zero or negative, reject the trade.

    use_portfolio_remaining_budget:
        If True, final risk budget cannot exceed remaining
        portfolio risk capacity.
    """
    base_risk_fraction: float
    min_risk_fraction: float
    max_risk_fraction: float

    min_vol_scalar: float
    max_vol_scalar: float

    favorable_regime_scalar: float
    neutral_regime_scalar: float
    hostile_regime_scalar: float

    use_kelly_haircut: bool = True
    kelly_fraction_multiplier: float = 0.25
    kelly_max_fraction_cap: float = 0.01
    reject_if_nonpositive_kelly: bool = False

    use_portfolio_remaining_budget: bool = True
    allow_zero_size: bool = True


@dataclass
class AdvancedRiskResult:
    """
    Full output from the Lesson 5 extension layer.

    We return the complete chain so the student can understand:
    - what the baseline risk was
    - what each advanced modifier did
    - what final size and risk emerged
    """
    status: AdvancedRiskStatus
    approved: bool
    reasons: List[str]
    notes: List[str]

    base_risk_fraction: float
    volatility_scalar: float
    regime_scalar: float

    kelly_fraction_raw: Optional[float]
    kelly_fraction_used: Optional[float]

    risk_fraction_after_vol_regime: float
    risk_fraction_after_kelly: float
    final_risk_fraction: float

    equity: float
    risk_budget_money_before_portfolio_cap: float
    portfolio_total_risk_limit_money: float
    portfolio_remaining_risk_money: float
    final_risk_budget_money: float

    per_unit_risk_money: float
    raw_units: float
    final_units: int
    final_risk_money: float

    reward_risk_multiple: Optional[float]
    summary: str


# ============================================================
# HELPERS
# ============================================================

def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def round_units_down_to_step(raw_units: float, min_qty: int, qty_step: int) -> int:
    """
    Round down so we do not exceed the intended risk.
    """
    if raw_units <= 0:
        return 0

    stepped = floor(raw_units / qty_step) * qty_step

    if stepped < min_qty:
        return 0

    return int(stepped)


def calculate_reward_risk_multiple(
    target_distance_points: Optional[float],
    effective_sizing_distance_points: float
) -> Optional[float]:
    """
    Optional reward/risk output for reporting.
    """
    if target_distance_points is None or effective_sizing_distance_points <= 0:
        return None
    return target_distance_points / effective_sizing_distance_points


# ============================================================
# ADVANCED MODIFIER 1 - VOLATILITY SCALING
# ============================================================

def calculate_volatility_scalar(
    volatility: VolatilitySnapshot,
    config: AdvancedRiskConfig
) -> float:
    """
    Simple volatility-aware scaling.

    If current volatility is ABOVE reference volatility,
    the scalar drops below 1.

    If current volatility is BELOW reference volatility,
    the scalar rises above 1 (but is clamped).

    Example:
    reference = 10
    current   = 20
    raw scalar = 10 / 20 = 0.5

    We clamp the result so the extension remains controlled.
    """
    if volatility.current_volatility <= 0 or volatility.reference_volatility <= 0:
        return 1.0

    raw_scalar = volatility.reference_volatility / volatility.current_volatility
    return clamp(raw_scalar, config.min_vol_scalar, config.max_vol_scalar)


# ============================================================
# ADVANCED MODIFIER 2 - REGIME SCALAR
# ============================================================

def get_regime_scalar(regime: RegimeLabel, config: AdvancedRiskConfig) -> float:
    """
    Return the configured regime multiplier.
    """
    if regime == RegimeLabel.FAVORABLE:
        return config.favorable_regime_scalar
    if regime == RegimeLabel.NEUTRAL:
        return config.neutral_regime_scalar
    return config.hostile_regime_scalar


# ============================================================
# ADVANCED MODIFIER 3 - KELLY CONCEPT
# ============================================================

def calculate_full_kelly_fraction(edge: EdgeEstimate) -> float:
    """
    Kelly fraction for a binary-like payoff model:

    Kelly = p - (q / b)

    where:
    p = win rate
    q = 1 - p
    b = payoff ratio

    This is only as good as the edge estimate supplied.
    """
    p = edge.win_rate
    q = 1.0 - p
    b = edge.payoff_ratio

    if b <= 0:
        return 0.0

    return p - (q / b)


def calculate_fractional_kelly_used(
    edge: EdgeEstimate,
    config: AdvancedRiskConfig
) -> tuple[float, float]:
    """
    Return:
    - raw full Kelly fraction
    - conservative Kelly fraction actually used

    We clamp Kelly because full Kelly is often too aggressive.
    """
    raw_kelly = calculate_full_kelly_fraction(edge)
    fractional_kelly = max(0.0, raw_kelly * config.kelly_fraction_multiplier)
    used_kelly = min(fractional_kelly, config.kelly_max_fraction_cap)
    return raw_kelly, used_kelly


# ============================================================
# ADVANCED MODIFIER 4 - PORTFOLIO REMAINING BUDGET
# ============================================================

def calculate_portfolio_total_risk_limit_money(portfolio: PortfolioState) -> float:
    """
    Total allowed live stop-based risk for the whole account.
    """
    return portfolio.current_equity * portfolio.max_total_open_risk_fraction


def calculate_portfolio_remaining_risk_money(portfolio: PortfolioState) -> float:
    """
    Remaining live stop-based risk capacity available for new trades.
    """
    total_limit = calculate_portfolio_total_risk_limit_money(portfolio)
    remaining = total_limit - portfolio.current_total_open_risk_money
    return max(0.0, remaining)


# ============================================================
# CORE ENGINE
# ============================================================

def evaluate_advanced_risk_extensions(
    trade: TradeProposal,
    instrument: InstrumentSpec,
    volatility: VolatilitySnapshot,
    regime: RegimeLabel,
    edge: EdgeEstimate,
    portfolio: PortfolioState,
    config: AdvancedRiskConfig
) -> AdvancedRiskResult:
    """
    Apply advanced risk extensions ON TOP OF a fixed-risk baseline.

    Flow:
    1. Start with base fixed risk fraction
    2. Apply volatility scalar
    3. Apply regime scalar
    4. Optionally apply Kelly haircut / cap
    5. Clamp risk fraction
    6. Convert to money budget
    7. Optionally cap by remaining portfolio risk budget
    8. Convert final budget into tradable size
    """
    reasons: List[str] = []
    notes: List[str] = []

    # --------------------------------------------------------
    # Validate basic sizing input
    # --------------------------------------------------------
    if trade.effective_sizing_distance_points <= 0:
        reasons.append("Effective sizing distance must be positive.")

    per_unit_risk_money = trade.effective_sizing_distance_points * instrument.point_value
    if per_unit_risk_money <= 0:
        reasons.append("Per-unit risk must be positive.")

    if reasons:
        return AdvancedRiskResult(
            status=AdvancedRiskStatus.REJECTED,
            approved=False,
            reasons=reasons,
            notes=notes,

            base_risk_fraction=config.base_risk_fraction,
            volatility_scalar=1.0,
            regime_scalar=1.0,

            kelly_fraction_raw=None,
            kelly_fraction_used=None,

            risk_fraction_after_vol_regime=0.0,
            risk_fraction_after_kelly=0.0,
            final_risk_fraction=0.0,

            equity=portfolio.current_equity,
            risk_budget_money_before_portfolio_cap=0.0,
            portfolio_total_risk_limit_money=calculate_portfolio_total_risk_limit_money(portfolio),
            portfolio_remaining_risk_money=calculate_portfolio_remaining_risk_money(portfolio),
            final_risk_budget_money=0.0,

            per_unit_risk_money=per_unit_risk_money,
            raw_units=0.0,
            final_units=0,
            final_risk_money=0.0,

            reward_risk_multiple=calculate_reward_risk_multiple(
                trade.target_distance_points,
                trade.effective_sizing_distance_points
            ),
            summary="Trade rejected because the sizing inputs are invalid."
        )

    # --------------------------------------------------------
    # Baseline -> volatility -> regime
    # --------------------------------------------------------
    vol_scalar = calculate_volatility_scalar(volatility, config)
    regime_scalar = get_regime_scalar(regime, config)

    risk_fraction_after_vol_regime = (
        config.base_risk_fraction * vol_scalar * regime_scalar
    )

    notes.append(
        f"Base risk fraction {config.base_risk_fraction:.4f} modified by "
        f"volatility scalar {vol_scalar:.3f} and regime scalar {regime_scalar:.3f}."
    )

    # --------------------------------------------------------
    # Kelly haircut / cap
    # --------------------------------------------------------
    raw_kelly, used_kelly = calculate_fractional_kelly_used(edge, config)

    risk_fraction_after_kelly = risk_fraction_after_vol_regime

    if config.use_kelly_haircut:
        if raw_kelly <= 0:
            notes.append(
                "Kelly estimate is non-positive. This suggests weak or negative estimated edge."
            )
            if config.reject_if_nonpositive_kelly:
                reasons.append("Trade rejected because Kelly estimate is non-positive.")
            else:
                # Conservative choice: shrink risk to minimum if Kelly is non-positive
                risk_fraction_after_kelly = min(
                    risk_fraction_after_vol_regime,
                    config.min_risk_fraction
                )
                notes.append(
                    "Kelly used conservatively as a haircut: risk fraction reduced to minimum clamp."
                )
        else:
            risk_fraction_after_kelly = min(risk_fraction_after_vol_regime, used_kelly)
            notes.append(
                f"Kelly cap applied. Raw Kelly = {raw_kelly:.4f}, "
                f"fractional Kelly used = {used_kelly:.4f}."
            )

    # --------------------------------------------------------
    # Final clamp on risk fraction
    # --------------------------------------------------------
    final_risk_fraction = clamp(
        risk_fraction_after_kelly,
        config.min_risk_fraction,
        config.max_risk_fraction
    )

    if final_risk_fraction < config.base_risk_fraction:
        notes.append("Final risk fraction is below the base level after advanced modifiers.")

    risk_budget_money_before_portfolio_cap = portfolio.current_equity * final_risk_fraction

    # --------------------------------------------------------
    # Portfolio remaining-risk cap
    # --------------------------------------------------------
    portfolio_total_risk_limit_money = calculate_portfolio_total_risk_limit_money(portfolio)
    portfolio_remaining_risk_money = calculate_portfolio_remaining_risk_money(portfolio)

    final_risk_budget_money = risk_budget_money_before_portfolio_cap

    if config.use_portfolio_remaining_budget:
        final_risk_budget_money = min(
            risk_budget_money_before_portfolio_cap,
            portfolio_remaining_risk_money
        )
        notes.append(
            f"Portfolio remaining-risk cap applied. Remaining portfolio budget = ${portfolio_remaining_risk_money:.2f}."
        )

    if final_risk_budget_money <= 0:
        reasons.append("No remaining portfolio risk budget is available for this trade.")

    # --------------------------------------------------------
    # Convert final budget into size
    # --------------------------------------------------------
    raw_units = (
        final_risk_budget_money / per_unit_risk_money
        if per_unit_risk_money > 0 else 0.0
    )

    final_units = round_units_down_to_step(
        raw_units=raw_units,
        min_qty=instrument.min_qty,
        qty_step=instrument.qty_step
    )

    if final_units > instrument.max_qty:
        final_units = instrument.max_qty
        notes.append(f"Final size capped at instrument max_qty={instrument.max_qty}.")

    minimum_unit_risk = instrument.min_qty * per_unit_risk_money
    if minimum_unit_risk > final_risk_budget_money and config.allow_zero_size:
        final_units = 0
        reasons.append(
            "Minimum tradable size exceeds the final risk budget after advanced modifiers."
        )

    final_risk_money = final_units * per_unit_risk_money
    reward_risk_multiple = calculate_reward_risk_multiple(
        trade.target_distance_points,
        trade.effective_sizing_distance_points
    )

    # --------------------------------------------------------
    # Final status classification
    # --------------------------------------------------------
    approved = len(reasons) == 0
    status = AdvancedRiskStatus.APPROVED

    if reasons:
        approved = False
        status = AdvancedRiskStatus.REJECTED
    elif final_risk_fraction < config.base_risk_fraction or final_risk_budget_money < risk_budget_money_before_portfolio_cap:
        status = AdvancedRiskStatus.APPROVED_WITH_REDUCTION

    # --------------------------------------------------------
    # Summary
    # --------------------------------------------------------
    if status == AdvancedRiskStatus.REJECTED:
        summary = "Trade rejected. " + " | ".join(reasons)
    elif status == AdvancedRiskStatus.APPROVED_WITH_REDUCTION:
        summary = (
            f"Trade approved with reduction. Final risk fraction = {final_risk_fraction:.4f}, "
            f"final size = {final_units}, final risk = ${final_risk_money:.2f}."
        )
    else:
        summary = (
            f"Trade approved. Final risk fraction = {final_risk_fraction:.4f}, "
            f"final size = {final_units}, final risk = ${final_risk_money:.2f}."
        )

    return AdvancedRiskResult(
        status=status,
        approved=approved,
        reasons=reasons,
        notes=notes,

        base_risk_fraction=config.base_risk_fraction,
        volatility_scalar=vol_scalar,
        regime_scalar=regime_scalar,

        kelly_fraction_raw=raw_kelly,
        kelly_fraction_used=used_kelly,

        risk_fraction_after_vol_regime=risk_fraction_after_vol_regime,
        risk_fraction_after_kelly=risk_fraction_after_kelly,
        final_risk_fraction=final_risk_fraction,

        equity=portfolio.current_equity,
        risk_budget_money_before_portfolio_cap=risk_budget_money_before_portfolio_cap,
        portfolio_total_risk_limit_money=portfolio_total_risk_limit_money,
        portfolio_remaining_risk_money=portfolio_remaining_risk_money,
        final_risk_budget_money=final_risk_budget_money,

        per_unit_risk_money=per_unit_risk_money,
        raw_units=raw_units,
        final_units=final_units,
        final_risk_money=final_risk_money,

        reward_risk_multiple=reward_risk_multiple,
        summary=summary
    )


# ============================================================
# DISPLAY HELPERS
# ============================================================

def print_separator(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_inputs(
    trade: TradeProposal,
    instrument: InstrumentSpec,
    volatility: VolatilitySnapshot,
    regime: RegimeLabel,
    edge: EdgeEstimate,
    portfolio: PortfolioState,
    config: AdvancedRiskConfig
) -> None:
    print("TRADE")
    for key, value in asdict(trade).items():
        print(f"{key}: {value}")

    print("\nINSTRUMENT")
    for key, value in asdict(instrument).items():
        print(f"{key}: {value}")

    print("\nVOLATILITY")
    for key, value in asdict(volatility).items():
        print(f"{key}: {value}")

    print("\nREGIME")
    print(f"regime: {regime.value}")

    print("\nEDGE ESTIMATE")
    for key, value in asdict(edge).items():
        print(f"{key}: {value}")

    print("\nPORTFOLIO")
    for key, value in asdict(portfolio).items():
        print(f"{key}: {value}")

    print("\nCONFIG")
    for key, value in asdict(config).items():
        print(f"{key}: {value}")


def print_result(result: AdvancedRiskResult) -> None:
    print("\nADVANCED RISK RESULT")
    print(f"status: {result.status.value}")
    print(f"approved: {result.approved}")
    print(f"summary: {result.summary}")

    print("\nRISK FRACTIONS")
    print(f"base_risk_fraction: {result.base_risk_fraction:.4f}")
    print(f"volatility_scalar: {result.volatility_scalar:.4f}")
    print(f"regime_scalar: {result.regime_scalar:.4f}")
    print(f"kelly_fraction_raw: {result.kelly_fraction_raw}")
    print(f"kelly_fraction_used: {result.kelly_fraction_used}")
    print(f"risk_fraction_after_vol_regime: {result.risk_fraction_after_vol_regime:.4f}")
    print(f"risk_fraction_after_kelly: {result.risk_fraction_after_kelly:.4f}")
    print(f"final_risk_fraction: {result.final_risk_fraction:.4f}")

    print("\nBUDGETS")
    print(f"equity: ${result.equity:.2f}")
    print(f"risk_budget_money_before_portfolio_cap: ${result.risk_budget_money_before_portfolio_cap:.2f}")
    print(f"portfolio_total_risk_limit_money: ${result.portfolio_total_risk_limit_money:.2f}")
    print(f"portfolio_remaining_risk_money: ${result.portfolio_remaining_risk_money:.2f}")
    print(f"final_risk_budget_money: ${result.final_risk_budget_money:.2f}")

    print("\nSIZING")
    print(f"per_unit_risk_money: ${result.per_unit_risk_money:.2f}")
    print(f"raw_units: {result.raw_units:.4f}")
    print(f"final_units: {result.final_units}")
    print(f"final_risk_money: ${result.final_risk_money:.2f}")
    print(f"reward_risk_multiple: {result.reward_risk_multiple}")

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
# ============================================================

def run_demo_case(
    title: str,
    trade: TradeProposal,
    instrument: InstrumentSpec,
    volatility: VolatilitySnapshot,
    regime: RegimeLabel,
    edge: EdgeEstimate,
    portfolio: PortfolioState,
    config: AdvancedRiskConfig
) -> None:
    print_separator(title)
    print_inputs(trade, instrument, volatility, regime, edge, portfolio, config)
    result = evaluate_advanced_risk_extensions(
        trade=trade,
        instrument=instrument,
        volatility=volatility,
        regime=regime,
        edge=edge,
        portfolio=portfolio,
        config=config
    )
    print_result(result)


def main() -> None:
    mes = InstrumentSpec(
        symbol="MES",
        point_value=5.0,
        min_qty=1,
        qty_step=1,
        max_qty=20
    )

    trade = TradeProposal(
        symbol="MES",
        direction=Direction.LONG,
        entry_price=5100.0,
        effective_sizing_distance_points=5.0,
        target_distance_points=12.5,
        setup_name="advanced_risk_demo"
    )

    config = AdvancedRiskConfig(
        base_risk_fraction=0.01,      # 1.0%
        min_risk_fraction=0.0025,     # 0.25%
        max_risk_fraction=0.0125,     # 1.25%

        min_vol_scalar=0.50,
        max_vol_scalar=1.20,

        favorable_regime_scalar=1.00,
        neutral_regime_scalar=0.75,
        hostile_regime_scalar=0.35,

        use_kelly_haircut=True,
        kelly_fraction_multiplier=0.25,
        kelly_max_fraction_cap=0.01,
        reject_if_nonpositive_kelly=False,

        use_portfolio_remaining_budget=True,
        allow_zero_size=True
    )

    # --------------------------------------------------------
    # CASE 1: FAVORABLE / CONTROLLED
    # Baseline-like case with mild reductions only.
    # --------------------------------------------------------
    run_demo_case(
        title="CASE 1 - FAVORABLE REGIME, NORMAL VOLATILITY, HEALTHY PORTFOLIO",
        trade=trade,
        instrument=mes,
        volatility=VolatilitySnapshot(current_volatility=10.0, reference_volatility=10.0),
        regime=RegimeLabel.FAVORABLE,
        edge=EdgeEstimate(win_rate=0.55, payoff_ratio=1.80),
        portfolio=PortfolioState(
            current_equity=25_000.0,
            current_total_open_risk_money=200.0,
            max_total_open_risk_fraction=0.03
        ),
        config=config
    )

    # --------------------------------------------------------
    # CASE 2: HIGH VOLATILITY -> RISK REDUCED
    # --------------------------------------------------------
    run_demo_case(
        title="CASE 2 - HIGH VOLATILITY REDUCES RISK",
        trade=trade,
        instrument=mes,
        volatility=VolatilitySnapshot(current_volatility=20.0, reference_volatility=10.0),
        regime=RegimeLabel.FAVORABLE,
        edge=EdgeEstimate(win_rate=0.55, payoff_ratio=1.80),
        portfolio=PortfolioState(
            current_equity=25_000.0,
            current_total_open_risk_money=200.0,
            max_total_open_risk_fraction=0.03
        ),
        config=config
    )

    # --------------------------------------------------------
    # CASE 3: HOSTILE REGIME + WEAK KELLY -> HEAVY REDUCTION
    # --------------------------------------------------------
    run_demo_case(
        title="CASE 3 - HOSTILE REGIME AND WEAK EDGE SHRINK RISK HARD",
        trade=trade,
        instrument=mes,
        volatility=VolatilitySnapshot(current_volatility=11.0, reference_volatility=10.0),
        regime=RegimeLabel.HOSTILE,
        edge=EdgeEstimate(win_rate=0.45, payoff_ratio=1.20),
        portfolio=PortfolioState(
            current_equity=25_000.0,
            current_total_open_risk_money=150.0,
            max_total_open_risk_fraction=0.03
        ),
        config=config
    )

    # --------------------------------------------------------
    # CASE 4: PORTFOLIO BUDGET ALMOST FULL -> TRADE CLIPPED
    # --------------------------------------------------------
    run_demo_case(
        title="CASE 4 - PORTFOLIO REMAINING-RISK CAP CLIPS THE TRADE",
        trade=trade,
        instrument=mes,
        volatility=VolatilitySnapshot(current_volatility=10.0, reference_volatility=10.0),
        regime=RegimeLabel.FAVORABLE,
        edge=EdgeEstimate(win_rate=0.58, payoff_ratio=1.90),
        portfolio=PortfolioState(
            current_equity=25_000.0,
            current_total_open_risk_money=700.0,  # near 3% cap = 750
            max_total_open_risk_fraction=0.03
        ),
        config=config
    )


if __name__ == "__main__":
    main()