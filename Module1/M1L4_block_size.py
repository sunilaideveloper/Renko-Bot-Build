from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Optional


SPEED_ORDER = ["very_fast", "fast", "medium", "slow", "very_slow"]

SPEED_DESCRIPTIONS = {
    "very_fast": "Ultra-responsive. Best suited to scalping, micro-moves, and very high activity structure.",
    "fast": "Responsive intraday setting. Useful for active momentum and shorter holding periods.",
    "medium": "Balanced setting. Often the best starting point for general intraday swing and structured testing.",
    "slow": "More selective setting. Better for cleaner swing structure and reduced noise.",
    "very_slow": "Macro / regime view. Useful for major trend structure and broad filtering rather than frequent signals.",
}

DIVISOR_MATRIX = {
    "<10":    {"very_fast": 56, "fast": 28, "medium": 14, "slow": 7, "very_slow": 4},
    "10-20":  {"very_fast": 53, "fast": 26, "medium": 13, "slow": 6, "very_slow": 4},
    "20-35":  {"very_fast": 50, "fast": 24, "medium": 12, "slow": 6, "very_slow": 4},
    "35-50":  {"very_fast": 36, "fast": 18, "medium": 9,  "slow": 5, "very_slow": 3},
    "50-75":  {"very_fast": 30, "fast": 15, "medium": 8,  "slow": 4, "very_slow": 2},
    "75-100": {"very_fast": 24, "fast": 12, "medium": 6,  "slow": 3, "very_slow": 2},
    ">100":   {"very_fast": 16, "fast": 8,  "medium": 4,  "slow": 2, "very_slow": 1},
}


@dataclass
class BlockSizeInput:
    annual_volatility: float
    current_price: float
    volatility_bucket: str
    tick_size: float
    selected_speed: str = "medium"
    override_block_size: Optional[float] = None
    instrument_name: str = "Unknown Instrument"


def annual_vol_to_decimal(annual_volatility: float) -> float:
    """
    Accept either 0.57 or 57 and convert both into decimal volatility form.
    """
    if annual_volatility <= 0:
        raise ValueError("annual_volatility must be greater than zero.")
    return annual_volatility / 100 if annual_volatility > 1 else annual_volatility


def expected_daily_move(current_price: float, annual_volatility: float) -> float:
    """
    Convert annual volatility into an expected daily move estimate using sqrt(252).
    """
    if current_price <= 0:
        raise ValueError("current_price must be greater than zero.")
    vol_decimal = annual_vol_to_decimal(annual_volatility)
    return current_price * vol_decimal / math.sqrt(252)


def round_to_tick(value: float, tick_size: float) -> float:
    """
    Round a raw block size to the nearest valid market tick.
    """
    if tick_size <= 0:
        raise ValueError("tick_size must be greater than zero.")
    return round(round(value / tick_size) * tick_size, 10)


def _validate_bucket(volatility_bucket: str) -> None:
    if volatility_bucket not in DIVISOR_MATRIX:
        raise ValueError(
            f"Unknown volatility bucket '{volatility_bucket}'. "
            f"Valid options are: {list(DIVISOR_MATRIX.keys())}"
        )


def _validate_selected_speed(selected_speed: str) -> None:
    if selected_speed not in SPEED_ORDER:
        raise ValueError(
            f"Unknown selected_speed '{selected_speed}'. "
            f"Valid options are: {SPEED_ORDER}"
        )


def _validate_override(override_block_size: Optional[float]) -> None:
    if override_block_size is not None and override_block_size <= 0:
        raise ValueError("override_block_size must be greater than zero if provided.")


def build_block_size_ladder(user_input: BlockSizeInput) -> dict:
    """
    Build the block-size ladder from the selected volatility regime and current market state.

    Output includes:
    - expected daily move
    - divisor row used
    - raw block sizes
    - rounded block sizes
    - selected final block size
    - whether final block came from selected speed or manual override
    """
    _validate_bucket(user_input.volatility_bucket)
    _validate_selected_speed(user_input.selected_speed)
    _validate_override(user_input.override_block_size)

    daily_move = expected_daily_move(
        current_price=user_input.current_price,
        annual_volatility=user_input.annual_volatility,
    )

    divisors = DIVISOR_MATRIX[user_input.volatility_bucket]

    raw_outputs = {
        speed: round(daily_move / divisor, 6)
        for speed, divisor in divisors.items()
    }

    rounded_outputs = {
        speed: round_to_tick(value, user_input.tick_size)
        for speed, value in raw_outputs.items()
    }

    if user_input.override_block_size is not None:
        selected_block = round_to_tick(user_input.override_block_size, user_input.tick_size)
        selected_source = "manual_override"
    else:
        selected_block = rounded_outputs[user_input.selected_speed]
        selected_source = f"speed_profile:{user_input.selected_speed}"

    return {
        "instrument_name": user_input.instrument_name,
        "annual_volatility_input": user_input.annual_volatility,
        "annual_volatility_decimal": annual_vol_to_decimal(user_input.annual_volatility),
        "current_price": user_input.current_price,
        "volatility_bucket": user_input.volatility_bucket,
        "tick_size": user_input.tick_size,
        "expected_daily_move": round(daily_move, 6),
        "divisors": divisors,
        "raw_block_sizes": raw_outputs,
        "rounded_block_sizes": rounded_outputs,
        "selected_speed": user_input.selected_speed,
        "selected_block_size": selected_block,
        "selected_block_source": selected_source,
        "override_block_size": user_input.override_block_size,
    }


def get_user_guide_text() -> str:
    return """
AUTO BLOCK SIZE TOOL — USER GUIDE
=================================

WHAT THIS TOOL IS
-----------------
This tool converts annual volatility and current price into a structured Renko block-size ladder.
It is designed to improve block selection discipline and reduce random guesswork.

WHAT THIS TOOL IS NOT
---------------------
It is not a holy grail.
It does not automatically know the perfect block size for every strategy.
It gives you a structured starting framework, not automatic trading genius.

CORE INPUTS
-----------
1. Annual volatility
   - Can be entered as 57 or 0.57
   - Represents the current market volatility regime

2. Current price
   - Use the current / latest price for the instrument

3. Volatility bucket
   - Choose the correct bucket for the current regime:
     <10, 10-20, 20-35, 35-50, 50-75, 75-100, >100

4. Tick size
   - Use the minimum valid price increment for the market
   - This matters because final block sizes must be operationally valid

5. Selected speed
   - Choose from:
     very_fast, fast, medium, slow, very_slow

HOW THE TOOL WORKS
------------------
1. Convert annual volatility into decimal form
2. Estimate expected daily move using:
     expected daily move = current price × annual volatility ÷ sqrt(252)
3. Select the divisor row from the chosen volatility bucket
4. Divide expected daily move by each divisor
5. Produce five speed outputs
6. Round all outputs to the correct market tick size
7. Select one final working block size
8. Optionally override that final block manually if needed

HOW TO THINK ABOUT THE SPEEDS
-----------------------------
very_fast
- Ultra-responsive
- Best for scalping, micro-moves, and high activity structure
- Usually noisier

fast
- Responsive intraday setting
- Useful for active momentum and shorter holding periods

medium
- Balanced setting
- Usually the best default starting point for testing

slow
- More selective
- Better for cleaner swing structure and less noise

very_slow
- Major trend / regime view
- Best for broad filtering and low activity structure

HOW TO CHOOSE PROPERLY
----------------------
- Day scalper:
  start with very_fast or fast
- Intraday swing:
  start with fast or medium
- Multi-day swing / position:
  start with medium or slow
- Big picture / regime filter:
  start with very_slow

GOOD PRACTICE
-------------
- Keep one anchor speed per market where possible
- Backtest adjacent speeds for robustness
- Do not keep changing block size every five minutes like a caffeinated squirrel
- If the structure is too noisy, slow it down
- If the structure is too dull, speed it up
- Record what you chose and why

OVERRIDE RULE
-------------
Manual override is allowed.
But it should be used deliberately, not emotionally.
If you override:
- round it to tick
- document the reason
- keep the change controlled

WHAT TO RECORD
--------------
For the final build record, note:
- instrument
- annual volatility used
- price used
- bucket chosen
- tick size
- speed chosen
- final selected block size
- override used or not
- why it was selected

BOTTOM LINE
-----------
This tool improves Renko block selection discipline.
It does not replace judgment.
It gives you a structured way to move from volatility and price into usable block-size choices.
""".strip()


def print_user_guide() -> None:
    print(get_user_guide_text())
    print()


def print_block_size_report(result: dict) -> None:
    print("BLOCK SIZE TOOL REPORT")
    print("======================")
    print(f"Instrument: {result['instrument_name']}")
    print(f"Annual volatility input: {result['annual_volatility_input']}")
    print(f"Annual volatility (decimal): {result['annual_volatility_decimal']:.6f}")
    print(f"Current price: {result['current_price']}")
    print(f"Volatility bucket: {result['volatility_bucket']}")
    print(f"Tick size: {result['tick_size']}")
    print(f"Expected daily move: {result['expected_daily_move']:.6f}")
    print()

    print("Divisors used:")
    for speed in SPEED_ORDER:
        print(f"  {speed}: {result['divisors'][speed]}")
    print()

    print("Raw block sizes:")
    for speed in SPEED_ORDER:
        print(f"  {speed}: {result['raw_block_sizes'][speed]:.6f}")
    print()

    print("Rounded block sizes:")
    for speed in SPEED_ORDER:
        print(f"  {speed}: {result['rounded_block_sizes'][speed]:.6f}")
    print()

    print(f"Selected speed: {result['selected_speed']}")
    print(f"Selected block size: {result['selected_block_size']:.6f}")
    print(f"Selected block source: {result['selected_block_source']}")

    if result["override_block_size"] is not None:
        print(f"Manual override input: {result['override_block_size']}")
    print()

    print("Speed guide:")
    for speed in SPEED_ORDER:
        print(f"  {speed}: {SPEED_DESCRIPTIONS[speed]}")


if __name__ == "__main__":
    print_user_guide()

    example = BlockSizeInput(
        annual_volatility=57,
        current_price=77.4,
        volatility_bucket="50-75",
        tick_size=0.01,
        selected_speed="medium",
        override_block_size=None,
        instrument_name="Example Market",
    )

    result = build_block_size_ladder(example)
    print_block_size_report(result)