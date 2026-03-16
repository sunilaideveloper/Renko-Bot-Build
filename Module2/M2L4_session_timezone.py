# M2L4_session_timezone.py

from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from typing import Literal, Optional

import pandas as pd

# Module 1 import:
# We use the established Renko engine here to prove that session treatment
# changes the actual downstream structure.
from M1L1L2L3_renko_engine import RenkoConfig, build_renko_engine

# Module 2 Lesson 2 imports:
# These functions let us:
# - standardise raw bars into the internal schema
# - assert that the schema is still valid after filtering
# - trim the result down for Renko handoff
from M2L2_standard_data_schema import (
    STANDARD_SCHEMA_COLUMNS,
    normalise_standard_bars,
    assert_standard_bar_schema,
    prepare_renko_input,
)


# =========================================================
# TYPE DEFINITIONS
# =========================================================

# The session filter only has two teaching modes in this lesson:
# 1. all_session  -> keep everything
# 2. time_window  -> keep only bars inside a declared time window
SessionMode = Literal["all_session", "time_window"]


# =========================================================
# SESSION CONFIGURATION MODEL
# =========================================================

@dataclass
class SessionConfig:
    """
    Defines how the bot should interpret session rules.

    Why this exists:
    - We do not want session rules buried in random if-statements.
    - We want one clear object that describes:
      - the session name
      - the mode
      - the timezone used for session evaluation
      - the session clock window
      - which weekdays are allowed
    """
    session_name: str
    mode: SessionMode = "all_session"
    session_timezone: str = "UTC"
    session_start: Optional[str] = None
    session_end: Optional[str] = None
    allowed_weekdays: tuple[int, ...] = (0, 1, 2, 3, 4)

    def describe(self) -> str:
        """
        Build a readable text description of the session config.
        Useful in lesson prints and debugging.
        """
        if self.mode == "all_session":
            return (
                f"{self.session_name} | "
                f"mode=all_session | "
                f"session_timezone={self.session_timezone}"
            )

        return (
            f"{self.session_name} | "
            f"mode=time_window | "
            f"session_timezone={self.session_timezone} | "
            f"session_start={self.session_start} | "
            f"session_end={self.session_end} | "
            f"allowed_weekdays={self.allowed_weekdays}"
        )


# =========================================================
# REFERENCE SESSION SETTINGS FOR THE LESSON
# =========================================================

# Keep everything.
REFERENCE_ALL_SESSION = SessionConfig(
    session_name="ALL_SESSION",
    mode="all_session",
    session_timezone="UTC",
)

# Reference stock / ETF session default used in the lesson:
# New York regular trading hours.
REFERENCE_US_EQUITY_RTH = SessionConfig(
    session_name="US_EQUITY_RTH",
    mode="time_window",
    session_timezone="America/New_York",
    session_start="09:30",
    session_end="16:00",
    allowed_weekdays=(0, 1, 2, 3, 4),
)


# =========================================================
# GENERAL UTILITY PRINT HELPERS
# =========================================================

def print_section_title(title: str) -> None:
    """
    Print a clear divider so the lesson output is easy to read.
    """
    print("=" * 100)
    print(title)
    print("=" * 100)


# =========================================================
# TIME / SESSION HELPER FUNCTIONS
# =========================================================

def parse_hhmm(value: str) -> time:
    """
    Convert a string like '09:30' into a Python time object.

    Why this exists:
    - Session windows are easiest to declare as readable strings
      in the lesson config.
    - The filter logic needs real time objects for comparison.
    """
    if value is None:
        raise ValueError("Session time string cannot be None.")

    hour_str, minute_str = value.split(":")
    return time(hour=int(hour_str), minute=int(minute_str))


def build_clock_mask(
    *,
    original_utc_index: pd.DatetimeIndex,
    local_index: pd.DatetimeIndex,
    start_t: time,
    end_t: time,
) -> pd.Series:
    """
    Build the time-of-day filter mask for the session window.

    Important detail:
    - We evaluate the session in local market time
    - But we keep the mask indexed to the original UTC index
      so the internal system can stay on one UTC standard

    This function supports:
    - normal same-day windows (e.g. 09:30 to 16:00)
    - cross-midnight windows (e.g. 18:00 to 17:00)
    """
    local_times = pd.Series(local_index.time, index=original_utc_index)

    # Normal same-day session window
    if start_t <= end_t:
        return (local_times >= start_t) & (local_times <= end_t)

    # Cross-midnight session window
    return (local_times >= start_t) | (local_times <= end_t)


# =========================================================
# SESSION DEBUG / FILTERING FUNCTIONS
# =========================================================

def build_session_debug_view(df: pd.DataFrame, config: SessionConfig) -> pd.DataFrame:
    """
    Build a readable debug dataframe showing how the session logic
    sees each row.

    Why this exists:
    - Session filtering can otherwise feel invisible or magical.
    - We want students to see:
      - local timestamp
      - local clock time
      - weekday
      - whether the row is in session or not

    Important:
    - This debug view is for inspection.
    - It is NOT the clean output we hand downstream.
    """
    assert_standard_bar_schema(df)

    debug_df = df.copy()

    # Convert the UTC internal index into the session's local timezone
    # so we can evaluate market hours correctly.
    local_index = debug_df.index.tz_convert(config.session_timezone)

    # Add readable local-time inspection fields.
    debug_df["LocalTimestamp"] = local_index
    debug_df["LocalDate"] = local_index.date
    debug_df["LocalTime"] = local_index.strftime("%H:%M")
    debug_df["LocalWeekday"] = local_index.weekday
    debug_df["SessionName"] = config.session_name

    # Weekday rule:
    # Only keep rows whose local weekday is allowed.
    weekday_mask = pd.Series(local_index.weekday, index=debug_df.index).isin(
        config.allowed_weekdays
    )

    # Time-of-day rule:
    # all_session = keep all clock times
    # time_window = apply the configured session clock
    if config.mode == "all_session":
        time_mask = pd.Series(True, index=debug_df.index)
    else:
        if config.session_start is None or config.session_end is None:
            raise ValueError(
                "time_window mode requires both session_start and session_end."
            )

        start_t = parse_hhmm(config.session_start)
        end_t = parse_hhmm(config.session_end)

        time_mask = build_clock_mask(
            original_utc_index=debug_df.index,
            local_index=local_index,
            start_t=start_t,
            end_t=end_t,
        )

    # Final session membership result:
    # a row must pass BOTH the weekday rule and the clock-time rule.
    debug_df["InConfiguredSession"] = weekday_mask & time_mask

    return debug_df


def apply_session_treatment(df: pd.DataFrame, config: SessionConfig) -> pd.DataFrame:
    """
    Apply the session rules to a standardised dataframe.

    Important design rule:
    - The internal system stays in UTC
    - Session logic is evaluated in the declared local market timezone
    - The returned dataframe is still the clean standard schema

    This is the production-style filtered output for downstream use.
    """
    assert_standard_bar_schema(df)

    # If the mode is all_session, keep the whole dataframe unchanged.
    if config.mode == "all_session":
        output = df.copy()
        assert_standard_bar_schema(output)
        return output

    # For time_window mode, build the debug view first so we can
    # evaluate local time and session membership cleanly.
    debug_view = build_session_debug_view(df, config)

    # Keep only rows that passed the session rules.
    filtered = debug_view.loc[debug_view["InConfiguredSession"]].copy()

    # Strip out the extra debug columns before handing the result onward.
    filtered = filtered[STANDARD_SCHEMA_COLUMNS].copy()

    # Make sure the result still satisfies the standard schema contract.
    assert_standard_bar_schema(filtered)

    return filtered


# =========================================================
# SESSION REPORTING
# =========================================================

def build_session_report(
    original_df: pd.DataFrame,
    filtered_df: pd.DataFrame,
    config: SessionConfig,
) -> dict:
    """
    Build a readable report describing what the session treatment did.

    This helps the student answer:
    - how many rows were removed?
    - what does the start/end look like before filtering?
    - what does it look like after filtering?
    - what timezone was used to interpret the session?
    """
    assert_standard_bar_schema(original_df)
    assert_standard_bar_schema(filtered_df)

    rows_before = int(len(original_df))
    rows_after = int(len(filtered_df))
    rows_removed = rows_before - rows_after

    report = {
        "session_name": config.session_name,
        "mode": config.mode,
        "session_timezone": config.session_timezone,
        "session_start": config.session_start,
        "session_end": config.session_end,
        "allowed_weekdays": config.allowed_weekdays,
        "rows_before": rows_before,
        "rows_after": rows_after,
        "rows_removed": rows_removed,
        "pct_removed": round((rows_removed / rows_before) * 100, 2) if rows_before else 0.0,
        "utc_start_before": str(original_df.index.min()) if rows_before else None,
        "utc_end_before": str(original_df.index.max()) if rows_before else None,
        "utc_start_after": str(filtered_df.index.min()) if rows_after else None,
        "utc_end_after": str(filtered_df.index.max()) if rows_after else None,
        "local_start_before": (
            str(original_df.index.min().tz_convert(config.session_timezone))
            if rows_before else None
        ),
        "local_end_before": (
            str(original_df.index.max().tz_convert(config.session_timezone))
            if rows_before else None
        ),
        "local_start_after": (
            str(filtered_df.index.min().tz_convert(config.session_timezone))
            if rows_after else None
        ),
        "local_end_after": (
            str(filtered_df.index.max().tz_convert(config.session_timezone))
            if rows_after else None
        ),
    }

    return report


def print_session_report(
    original_df: pd.DataFrame,
    filtered_df: pd.DataFrame,
    config: SessionConfig,
) -> None:
    """
    Print the session report cleanly.
    """
    report = build_session_report(original_df, filtered_df, config)

    print("SESSION REPORT")
    print("--------------")
    for key, value in report.items():
        print(f"{key}: {value}")
    print()


# =========================================================
# SYNTHETIC LESSON DATA
# =========================================================

def build_synthetic_intraday_day() -> pd.DataFrame:
    """
    Build one synthetic market day with:
    - pre-market movement
    - regular-session movement
    - post-market movement

    Why we use synthetic data here:
    - It removes API dependency from the lesson
    - It makes the lesson reproducible
    - It lets us control the price path so the effect of session filtering
      is easier to see

    The raw data is created in America/New_York local time and later
    standardised into UTC by the Lesson 2 schema layer.
    """
    local_index = pd.date_range(
        start="2026-01-05 07:00:00",
        end="2026-01-05 18:00:00",
        freq="min",
        tz="America/New_York",
    )

    closes: list[float] = []

    for ts in local_index:
        local_t = ts.time()

        # Pre-market:
        # slow drift higher before the regular session opens
        if local_t < pd.Timestamp("09:30").time():
            minutes_from_0700 = (ts.hour * 60 + ts.minute) - (7 * 60)
            close = 100.0 + (minutes_from_0700 * 0.015)

        # Morning regular session:
        # stronger push higher
        elif local_t <= pd.Timestamp("12:00").time():
            minutes_from_0930 = (ts.hour * 60 + ts.minute) - (9 * 60 + 30)
            close = 102.25 + (minutes_from_0930 * 0.020)

        # Midday fade:
        elif local_t <= pd.Timestamp("14:30").time():
            minutes_from_1200 = (ts.hour * 60 + ts.minute) - (12 * 60)
            close = 105.25 - (minutes_from_1200 * 0.018)

        # Afternoon rebound:
        elif local_t <= pd.Timestamp("16:00").time():
            minutes_from_1430 = (ts.hour * 60 + ts.minute) - (14 * 60 + 30)
            close = 102.55 + (minutes_from_1430 * 0.022)

        # Post-market:
        # drift lower after the cash session ends
        else:
            minutes_from_1600 = (ts.hour * 60 + ts.minute) - (16 * 60)
            close = 104.53 - (minutes_from_1600 * 0.010)

        closes.append(round(close, 4))

    raw_df = pd.DataFrame(index=local_index)

    # We deliberately use provider-style lower-case names here
    # so the Lesson 2 schema layer still has real work to do.
    raw_df["open"] = closes
    raw_df["high"] = [round(x + 0.08, 4) for x in closes]
    raw_df["low"] = [round(x - 0.08, 4) for x in closes]
    raw_df["close"] = closes

    # Give regular session bars higher volume than pre/post market
    # so the student can see the session texture more clearly.
    raw_df["volume"] = [
        400 if ts.time() < pd.Timestamp("09:30").time()
        else 1500 if ts.time() <= pd.Timestamp("16:00").time()
        else 600
        for ts in local_index
    ]

    return raw_df


# =========================================================
# RENKO COMPARISON HELPERS
# =========================================================

def print_renko_summary(label: str, renko_df: pd.DataFrame) -> None:
    """
    Print a clean summary of the Renko output.
    """
    print(label)
    print("-" * len(label))
    print(f"Renko rows: {len(renko_df)}")

    if renko_df.empty:
        print("No Renko bricks produced.")
    else:
        preview_cols = [
            "BrickTime",
            "BrickOpen",
            "BrickClose",
            "Direction",
            "BrickIndex",
            "IsReversal",
        ]
        preview_cols = [col for col in preview_cols if col in renko_df.columns]
        print(renko_df[preview_cols].head(15))

    print()


# =========================================================
# MAIN LESSON DEMO
# =========================================================

def run_lesson_4_demo() -> None:
    """
    Main runnable lesson function.

    Teaching flow:
    1. build synthetic raw data
    2. standardise it using Lesson 2 schema logic
    3. inspect a session debug view
    4. apply all-session and RTH treatments
    5. compare reports
    6. compare Renko outputs
    """
    print_section_title("LESSON 4 — SESSION AND TIMEZONE HANDLING DEMO")

    print(
        "This lesson shows why session treatment is structural, not cosmetic.\n"
        "We start with one synthetic market day, standardise it into the internal schema,\n"
        "then compare an all-session path against a New York regular trading hours path.\n"
        "Finally, we feed both into the same Renko engine and compare the result."
    )
    print()

    # -----------------------------------------------------
    # STEP 1: BUILD RAW SYNTHETIC DATA
    # -----------------------------------------------------
    raw_df = build_synthetic_intraday_day()

    print_section_title("RAW SYNTHETIC INPUT")
    print(raw_df.head())
    print()
    print("Raw rows:", len(raw_df))
    print("Raw local start:", raw_df.index.min())
    print("Raw local end:", raw_df.index.max())
    print()

    # -----------------------------------------------------
    # STEP 2: STANDARDISE INTO THE INTERNAL SCHEMA
    # -----------------------------------------------------
    # This proves Lesson 4 sits on top of Lesson 2.
    standardised_df = normalise_standard_bars(
        raw_df=raw_df,
        symbol="SPY",
        timeframe="1m",
        provider="synthetic_demo",
        source_symbol="SPY",
        output_timezone="UTC",
    )

    print_section_title("STANDARDISED INTERNAL OUTPUT")
    print(standardised_df.head())
    print()
    print(f"Standardised rows: {len(standardised_df)}")
    print(f"UTC start: {standardised_df.index.min()}")
    print(f"UTC end:   {standardised_df.index.max()}")
    print()

    # -----------------------------------------------------
    # STEP 3: BUILD A SESSION DEBUG VIEW
    # -----------------------------------------------------
    # This is not the final filtered output.
    # It is the teaching view that shows how the session logic
    # interprets the bars in local time.
    debug_view = build_session_debug_view(
        standardised_df,
        REFERENCE_US_EQUITY_RTH,
    )

    print_section_title("SESSION DEBUG VIEW — US EQUITY RTH")
    print(
        debug_view[
            [
                "Open",
                "Close",
                "LocalTimestamp",
                "LocalTime",
                "LocalWeekday",
                "InConfiguredSession",
            ]
        ].head(25)
    )
    print()

    # -----------------------------------------------------
    # STEP 4: APPLY TWO DIFFERENT SESSION TREATMENTS
    # -----------------------------------------------------
    all_session_df = apply_session_treatment(
        standardised_df,
        REFERENCE_ALL_SESSION,
    )

    rth_df = apply_session_treatment(
        standardised_df,
        REFERENCE_US_EQUITY_RTH,
    )

    # -----------------------------------------------------
    # STEP 5: PRINT SESSION REPORTS
    # -----------------------------------------------------
    print_section_title("ALL-SESSION REPORT")
    print_session_report(
        standardised_df,
        all_session_df,
        REFERENCE_ALL_SESSION,
    )

    print_section_title("RTH SESSION REPORT")
    print_session_report(
        standardised_df,
        rth_df,
        REFERENCE_US_EQUITY_RTH,
    )

    # -----------------------------------------------------
    # STEP 6: FEED BOTH PATHS INTO THE SAME RENKO ENGINE
    # -----------------------------------------------------
    renko_config = RenkoConfig(
        brick_size=0.50,
        reversal_bricks=2,
        confirmation_timeframe="1-minute-close",
        price_column="Close",
        require_bar_close_confirmation=True,
    )

    all_session_renko = build_renko_engine(
        prepare_renko_input(all_session_df),
        renko_config,
    )

    rth_renko = build_renko_engine(
        prepare_renko_input(rth_df),
        renko_config,
    )

    # -----------------------------------------------------
    # STEP 7: PRINT THE RENKO COMPARISON
    # -----------------------------------------------------
    print_section_title("RENKO COMPARISON")
    print_renko_summary("ALL-SESSION RENKO", all_session_renko)
    print_renko_summary("RTH RENKO", rth_renko)

    print("COMPARISON SUMMARY")
    print("------------------")
    print(f"All-session market rows: {len(all_session_df)}")
    print(f"RTH market rows:         {len(rth_df)}")
    print(f"All-session Renko rows:  {len(all_session_renko)}")
    print(f"RTH Renko rows:          {len(rth_renko)}")
    print()
    print(
        "Key lesson:\n"
        "Same symbol, same timeframe, same schema, same Renko engine, same brick settings —\n"
        "but different session treatment changes the actual structural result."
    )
    print()


# =========================================================
# SCRIPT ENTRY POINT
# =========================================================

if __name__ == "__main__":
    run_lesson_4_demo()