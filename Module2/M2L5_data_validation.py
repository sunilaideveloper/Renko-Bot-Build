# M2L5_data_validation.py

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

# Module 1 import:
# We use the established Renko engine here so the lesson can prove
# that valid data is allowed through and invalid data is blocked.
from M1L1L2L3_renko_engine import RenkoConfig, build_renko_engine

# Module 2 Lesson 2 imports:
# These give us the standard internal schema and the Renko handoff helper.
from M2L2_standard_data_schema import (
    STANDARD_SCHEMA_COLUMNS,
    normalise_standard_bars,
    prepare_renko_input,
)


# =========================================================
# DATA STRUCTURES
# =========================================================

@dataclass
class ValidationIssue:
    """
    Represents one validation finding.

    Why this exists:
    - We do not want vague print statements scattered around the code.
    - We want each issue to have:
      - a severity
      - a code
      - a readable message
      - useful details
    """
    severity: str   # "ERROR" or "WARNING"
    code: str
    message: str
    details: dict = field(default_factory=dict)


@dataclass
class DataValidationConfig:
    """
    Controls which validation checks are active.

    Why this exists:
    - Different workflows may want slightly different strictness.
    - Historical research does not always need staleness checks.
    - Some learners may want warnings to remain warnings,
      while others may want warnings to fail the handoff too.
    """
    expected_timeframe: str = "1m"

    detect_missing_rows: bool = True
    detect_duplicates: bool = True
    detect_ordering: bool = True
    detect_missing_ohlc: bool = True

    detect_staleness: bool = False
    max_staleness_minutes: Optional[int] = None
    reference_timestamp: Optional[pd.Timestamp] = None

    # If True, warnings also fail the validation.
    # If False, warnings are still reported but the handoff may continue.
    fail_on_warning: bool = False


@dataclass
class DataValidationReport:
    """
    Final validation result for one dataframe.
    """
    passed: bool
    error_count: int
    warning_count: int
    rows: int
    start: Optional[str]
    end: Optional[str]
    issues: list[ValidationIssue] = field(default_factory=list)


# =========================================================
# GENERAL UTILITY FUNCTIONS
# =========================================================

def print_section_title(title: str) -> None:
    """
    Print a clear divider so lesson output is easier to read.
    """
    print("=" * 100)
    print(title)
    print("=" * 100)


def add_issue(
    issues: list[ValidationIssue],
    severity: str,
    code: str,
    message: str,
    details: Optional[dict] = None,
) -> None:
    """
    Append one issue into the issue list.

    Why this exists:
    - Keeps issue creation consistent
    - Avoids repeated boilerplate
    """
    issues.append(
        ValidationIssue(
            severity=severity,
            code=code,
            message=message,
            details=details or {},
        )
    )


def timeframe_to_timedelta(timeframe: str) -> pd.Timedelta:
    """
    Convert a lesson timeframe string into a pandas Timedelta.

    Why this exists:
    - Missing-row detection needs to know the expected bar interval.
    """
    mapping = {
        "1m": pd.Timedelta(minutes=1),
        "5m": pd.Timedelta(minutes=5),
        "15m": pd.Timedelta(minutes=15),
        "30m": pd.Timedelta(minutes=30),
        "1h": pd.Timedelta(hours=1),
        "1d": pd.Timedelta(days=1),
    }

    if timeframe not in mapping:
        raise ValueError(
            f"Unsupported timeframe '{timeframe}'. "
            f"Valid options: {list(mapping.keys())}"
        )

    return mapping[timeframe]


# =========================================================
# BASE STRUCTURE VALIDATION
# =========================================================

def validate_base_structure(df: pd.DataFrame, issues: list[ValidationIssue]) -> None:
    """
    Check that the object is at least structurally close to what the
    validation layer expects.

    Important:
    - We do not use the strict Lesson 2 schema assertion here because
      Lesson 5 is specifically meant to detect and report faults.
    - This function checks the minimum structural assumptions before
      running deeper validation logic.
    """
    if df is None:
        add_issue(
            issues,
            "ERROR",
            "DATAFRAME_NONE",
            "Input dataframe is None.",
        )
        return

    if not isinstance(df, pd.DataFrame):
        add_issue(
            issues,
            "ERROR",
            "NOT_DATAFRAME",
            "Input object is not a pandas DataFrame.",
            {"type": str(type(df))},
        )
        return

    if df.empty:
        add_issue(
            issues,
            "ERROR",
            "EMPTY_DATAFRAME",
            "Input dataframe is empty.",
        )
        return

    if not isinstance(df.index, pd.DatetimeIndex):
        add_issue(
            issues,
            "ERROR",
            "INDEX_NOT_DATETIME",
            "Input dataframe index must be a DatetimeIndex.",
            {"index_type": str(type(df.index))},
        )
        return

    if df.index.tz is None:
        add_issue(
            issues,
            "ERROR",
            "TIMESTAMP_NOT_TZ_AWARE",
            "Timestamps must be timezone-aware.",
        )

    missing_columns = [col for col in STANDARD_SCHEMA_COLUMNS if col not in df.columns]
    if missing_columns:
        add_issue(
            issues,
            "ERROR",
            "MISSING_STANDARD_COLUMNS",
            "Standard schema columns are missing.",
            {"missing_columns": missing_columns},
        )


# =========================================================
# SPECIFIC VALIDATION CHECKS
# =========================================================

def validate_missing_ohlc(df: pd.DataFrame, issues: list[ValidationIssue]) -> None:
    """
    Detect rows where OHLC values are missing.

    Why this matters:
    - Missing Open/High/Low/Close values make bar data structurally unsafe.
    - We treat this as an ERROR.
    """
    required = ["Open", "High", "Low", "Close"]

    missing_mask = df[required].isna().any(axis=1)
    missing_count = int(missing_mask.sum())

    if missing_count > 0:
        sample_times = [str(ts) for ts in df.index[missing_mask][:5]]
        add_issue(
            issues,
            "ERROR",
            "MISSING_OHLC_VALUES",
            "One or more rows contain missing OHLC values.",
            {
                "missing_row_count": missing_count,
                "sample_timestamps": sample_times,
            },
        )


def validate_ordering(df: pd.DataFrame, issues: list[ValidationIssue]) -> None:
    """
    Detect if timestamps are not sorted in ascending order.

    Why this matters:
    - Time-series logic assumes correct sequence order.
    - Renko construction and later rolling logic depend on this.
    """
    if not df.index.is_monotonic_increasing:
        add_issue(
            issues,
            "ERROR",
            "TIMESTAMPS_NOT_SORTED",
            "Timestamps are not sorted in ascending order.",
        )


def validate_duplicates(df: pd.DataFrame, issues: list[ValidationIssue]) -> None:
    """
    Detect duplicate timestamps.

    Why this matters:
    - Duplicate timestamps often appear after bad merges or overlapping loads.
    - This can distort the sequence and the handoff into Renko.
    """
    duplicate_mask = df.index.duplicated(keep=False)
    duplicate_count = int(duplicate_mask.sum())

    if duplicate_count > 0:
        sample_times = [str(ts) for ts in df.index[duplicate_mask][:5]]
        add_issue(
            issues,
            "ERROR",
            "DUPLICATE_TIMESTAMPS",
            "Duplicate timestamps detected.",
            {
                "duplicate_row_count": duplicate_count,
                "sample_timestamps": sample_times,
            },
        )


def validate_missing_rows(df: pd.DataFrame, timeframe: str, issues: list[ValidationIssue]) -> None:
    """
    Detect gaps larger than the expected bar interval.

    Important design choice:
    - In this lesson, missing-row / gap detection is treated as a WARNING
      by default rather than an automatic ERROR.
    - Why? Because some workflows may want to inspect the gap and continue,
      while others may choose to fail on warnings using fail_on_warning=True.
    """
    if len(df) < 2:
        return

    expected_delta = timeframe_to_timedelta(timeframe)

    # Compute differences between consecutive timestamps.
    diffs = pd.Series(df.index[1:] - df.index[:-1], index=df.index[1:])

    # Any gap larger than the expected interval is suspicious.
    gap_mask = diffs > expected_delta

    if gap_mask.any():
        gap_rows = diffs[gap_mask]

        # Estimate how many missing rows are implied by the oversized gaps.
        estimated_missing_rows = int(
            sum((gap / expected_delta) - 1 for gap in gap_rows)
        )

        sample_gaps = []
        for ts, gap in gap_rows.head(5).items():
            sample_gaps.append(
                {
                    "timestamp_after_gap": str(ts),
                    "gap": str(gap),
                }
            )

        add_issue(
            issues,
            "WARNING",
            "MISSING_ROWS_OR_TIME_GAPS",
            "Timestamp gaps larger than the expected bar interval were detected.",
            {
                "expected_interval": str(expected_delta),
                "gap_count": int(gap_mask.sum()),
                "estimated_missing_rows": estimated_missing_rows,
                "sample_gaps": sample_gaps,
            },
        )


def validate_staleness(
    df: pd.DataFrame,
    reference_timestamp: pd.Timestamp,
    max_staleness_minutes: int,
    issues: list[ValidationIssue],
) -> None:
    """
    Detect stale data by comparing the latest timestamp in the dataframe
    against a reference time.

    Why this matters:
    - In near-live or operational workflows, "latest known bar" may be too old.
    - In pure historical research, this may be irrelevant.
    """
    latest_timestamp = pd.Timestamp(df.index.max())

    # Normalise everything to UTC before comparing.
    if latest_timestamp.tzinfo is None:
        latest_timestamp = latest_timestamp.tz_localize("UTC")
    else:
        latest_timestamp = latest_timestamp.tz_convert("UTC")

    ref_ts = pd.Timestamp(reference_timestamp)
    if ref_ts.tzinfo is None:
        ref_ts = ref_ts.tz_localize("UTC")
    else:
        ref_ts = ref_ts.tz_convert("UTC")

    staleness = ref_ts - latest_timestamp
    max_allowed = pd.Timedelta(minutes=max_staleness_minutes)

    if staleness > max_allowed:
        add_issue(
            issues,
            "ERROR",
            "STALE_DATA",
            "Latest timestamp is older than the allowed staleness threshold.",
            {
                "latest_timestamp": str(latest_timestamp),
                "reference_timestamp": str(ref_ts),
                "staleness": str(staleness),
                "max_allowed": str(max_allowed),
            },
        )


# =========================================================
# MAIN VALIDATION API
# =========================================================

def validate_standard_bars(
    df: pd.DataFrame,
    config: DataValidationConfig,
) -> DataValidationReport:
    """
    Run the full validation sequence for one standardised dataframe.

    High-level flow:
    1. base structure checks
    2. OHLC checks
    3. ordering checks
    4. duplicate checks
    5. gap / missing-row checks
    6. optional staleness checks
    7. final pass/fail decision
    """
    issues: list[ValidationIssue] = []

    # -----------------------------------------------------
    # STEP 1: BASE STRUCTURE CHECK
    # -----------------------------------------------------
    validate_base_structure(df, issues)

    # If base structure is broken, do not continue into deeper checks.
    # There is no point checking ordering or staleness on a non-datetime index.
    has_base_errors = any(issue.severity == "ERROR" for issue in issues)
    if has_base_errors:
        return DataValidationReport(
            passed=False,
            error_count=sum(1 for issue in issues if issue.severity == "ERROR"),
            warning_count=sum(1 for issue in issues if issue.severity == "WARNING"),
            rows=int(len(df)) if isinstance(df, pd.DataFrame) else 0,
            start=str(df.index.min()) if isinstance(df, pd.DataFrame) and len(df) > 0 else None,
            end=str(df.index.max()) if isinstance(df, pd.DataFrame) and len(df) > 0 else None,
            issues=issues,
        )

    # -----------------------------------------------------
    # STEP 2: CONTENT / SEQUENCE CHECKS
    # -----------------------------------------------------
    if config.detect_missing_ohlc:
        validate_missing_ohlc(df, issues)

    if config.detect_ordering:
        validate_ordering(df, issues)

    if config.detect_duplicates:
        validate_duplicates(df, issues)

    if config.detect_missing_rows:
        validate_missing_rows(df, config.expected_timeframe, issues)

    if config.detect_staleness:
        if config.reference_timestamp is None or config.max_staleness_minutes is None:
            raise ValueError(
                "Staleness detection requires both reference_timestamp and max_staleness_minutes."
            )

        validate_staleness(
            df,
            reference_timestamp=config.reference_timestamp,
            max_staleness_minutes=config.max_staleness_minutes,
            issues=issues,
        )

    # -----------------------------------------------------
    # STEP 3: FINAL PASS / FAIL DECISION
    # -----------------------------------------------------
    error_count = sum(1 for issue in issues if issue.severity == "ERROR")
    warning_count = sum(1 for issue in issues if issue.severity == "WARNING")

    passed = error_count == 0 and (warning_count == 0 or not config.fail_on_warning)

    return DataValidationReport(
        passed=passed,
        error_count=error_count,
        warning_count=warning_count,
        rows=int(len(df)),
        start=str(df.index.min()) if len(df) > 0 else None,
        end=str(df.index.max()) if len(df) > 0 else None,
        issues=issues,
    )


def print_validation_report(report: DataValidationReport) -> None:
    """
    Print a readable validation report.

    This is a major teaching output in the lesson.
    """
    print("DATA VALIDATION REPORT")
    print("----------------------")
    print(f"passed: {report.passed}")
    print(f"rows: {report.rows}")
    print(f"start: {report.start}")
    print(f"end: {report.end}")
    print(f"errors: {report.error_count}")
    print(f"warnings: {report.warning_count}")
    print()

    if not report.issues:
        print("No validation issues detected.")
        print()
        return

    print("ISSUES")
    for idx, issue in enumerate(report.issues, start=1):
        print(f"{idx}. [{issue.severity}] {issue.code}")
        print(f"   message: {issue.message}")
        if issue.details:
            print(f"   details: {issue.details}")
    print()


def raise_if_validation_failed(report: DataValidationReport) -> None:
    """
    Raise an exception if the validation report failed.

    Why this exists:
    - It gives us a clean fail-fast guard before Renko handoff.
    """
    if report.passed:
        return

    issue_summaries = [
        f"[{issue.severity}] {issue.code}: {issue.message}"
        for issue in report.issues
    ]
    joined = " | ".join(issue_summaries)
    raise ValueError(f"Data validation failed. {joined}")


def guard_data_for_renko(
    df: pd.DataFrame,
    config: DataValidationConfig,
) -> pd.DataFrame:
    """
    Validate the dataframe first.
    If validation passes, return Renko-ready OHLCV data.
    If validation fails, raise an error and block the handoff.

    This is the key protection boundary in the lesson.
    """
    report = validate_standard_bars(df, config)
    raise_if_validation_failed(report)

    # If validation passed, trim to the OHLCV structure expected by Module 1.
    return prepare_renko_input(df)


# =========================================================
# DEMO DATA BUILDERS
# =========================================================

def build_clean_standardised_df() -> pd.DataFrame:
    """
    Build one clean standardised 1-minute dataframe for the lesson.

    Why we build it this way:
    - We want a known-good baseline case.
    - We create simple raw provider-style data first,
      then pass it through the Lesson 2 schema layer.
    - This keeps Lesson 5 consistent with the rest of Module 2.
    """
    raw_index = pd.date_range(
        start="2026-01-05 14:30:00",
        periods=12,
        freq="min",
        tz="UTC",
    )

    raw_df = pd.DataFrame(
        {
            "open":   [100.0, 100.1, 100.4, 100.8, 101.1, 101.4, 101.0, 100.6, 100.2, 100.0, 100.4, 100.9],
            "high":   [100.1, 100.3, 100.6, 101.0, 101.3, 101.6, 101.2, 100.8, 100.4, 100.2, 100.7, 101.2],
            "low":    [99.9, 100.0, 100.2, 100.6, 100.9, 101.2, 100.8, 100.4, 100.0, 99.8, 100.2, 100.7],
            "close":  [100.0, 100.2, 100.5, 100.9, 101.2, 101.5, 100.9, 100.5, 100.1, 99.9, 100.5, 101.0],
            "volume": [1000, 1100, 1200, 1300, 1450, 1500, 1400, 1380, 1320, 1280, 1350, 1425],
        },
        index=raw_index,
    )

    standardised_df = normalise_standard_bars(
        raw_df=raw_df,
        symbol="SPY",
        timeframe="1m",
        provider="demo_source",
        source_symbol="SPY",
        output_timezone="UTC",
    )

    return standardised_df


def make_missing_row_case(df: pd.DataFrame) -> pd.DataFrame:
    """
    Remove one row from the middle of the sequence to create a time gap.
    """
    output = df.drop(df.index[5]).copy()
    return output


def make_duplicate_timestamp_case(df: pd.DataFrame) -> pd.DataFrame:
    """
    Duplicate one timestamp row to simulate a bad merge / overlap problem.
    """
    duplicate_row = df.iloc[[4]].copy()

    # Insert the duplicate into the dataframe.
    output = pd.concat([df.iloc[:6], duplicate_row, df.iloc[6:]])
    return output


def make_unordered_case(df: pd.DataFrame) -> pd.DataFrame:
    """
    Reorder a chunk of rows to simulate a sequencing problem.
    """
    output = pd.concat([df.iloc[:4], df.iloc[6:8], df.iloc[4:6], df.iloc[8:]]).copy()
    return output


def make_missing_ohlc_case(df: pd.DataFrame) -> pd.DataFrame:
    """
    Introduce a missing Close value into one row.
    """
    output = df.copy()
    output.iloc[3, output.columns.get_loc("Close")] = None
    return output


# =========================================================
# DEMO RUNNER
# =========================================================

def run_case(
    case_name: str,
    df: pd.DataFrame,
    config: DataValidationConfig,
) -> None:
    """
    Run one full lesson case.

    Teaching flow for each case:
    1. show the input preview
    2. run validation
    3. print the report
    4. attempt the Renko handoff
    5. show whether the guard allowed or blocked it
    """
    print_section_title(f"CASE: {case_name}")

    print("INPUT PREVIEW")
    print(df.head(8))
    print()

    # -----------------------------------------------------
    # STEP 1: VALIDATE THE DATA
    # -----------------------------------------------------
    report = validate_standard_bars(df, config)

    # -----------------------------------------------------
    # STEP 2: PRINT THE REPORT
    # -----------------------------------------------------
    print_validation_report(report)

    # -----------------------------------------------------
    # STEP 3: ATTEMPT RENKO HANDOFF
    # -----------------------------------------------------
    try:
        renko_ready = guard_data_for_renko(df, config)

        renko_config = RenkoConfig(
            brick_size=0.50,
            reversal_bricks=2,
            confirmation_timeframe="1-minute-close",
            price_column="Close",
            require_bar_close_confirmation=True,
        )

        renko_output = build_renko_engine(renko_ready, renko_config)

        print("RENKO HANDOFF RESULT")
        print("--------------------")
        print("Validation passed. Data was allowed into the Renko engine.")

        # Helpful teaching note for warnings:
        if report.warning_count > 0 and config.fail_on_warning is False:
            print(
                "Note: warnings were present, but fail_on_warning=False, "
                "so the handoff was still allowed."
            )

        print(f"Renko rows returned: {len(renko_output)}")

        if not renko_output.empty:
            preview_cols = [
                "BrickTime",
                "BrickOpen",
                "BrickClose",
                "Direction",
                "BrickIndex",
                "IsReversal",
            ]
            preview_cols = [col for col in preview_cols if col in renko_output.columns]
            print(renko_output[preview_cols])

        print()

    except Exception as exc:
        print("RENKO HANDOFF RESULT")
        print("--------------------")
        print("Validation blocked the handoff into Renko.")
        print(f"Reason: {exc}")
        print()


def run_lesson_5_demo() -> None:
    """
    Main runnable lesson function.

    This keeps Lesson 5 as one visible, sequential file.
    """
    print_section_title("LESSON 5 — DATA VALIDATION DEMO")

    print(
        "This lesson shows why clean-looking data is not automatically trustworthy.\n"
        "We start with one clean standardised dataset, then deliberately break it in\n"
        "controlled ways so the validation layer can detect and report the faults.\n"
        "Finally, we test whether the Renko handoff is allowed or blocked."
    )
    print()

    # -----------------------------------------------------
    # STEP 1: BUILD THE CLEAN BASE CASE
    # -----------------------------------------------------
    clean_df = build_clean_standardised_df()

    # This config treats gaps as warnings by default.
    clean_config = DataValidationConfig(
        expected_timeframe="1m",
        detect_missing_rows=True,
        detect_duplicates=True,
        detect_ordering=True,
        detect_missing_ohlc=True,
        detect_staleness=False,
        fail_on_warning=False,
    )

    # This config turns on staleness detection.
    stale_config = DataValidationConfig(
        expected_timeframe="1m",
        detect_missing_rows=True,
        detect_duplicates=True,
        detect_ordering=True,
        detect_missing_ohlc=True,
        detect_staleness=True,
        reference_timestamp=pd.Timestamp("2026-01-05 15:15:00+00:00"),
        max_staleness_minutes=3,
        fail_on_warning=False,
    )

    # -----------------------------------------------------
    # STEP 2: RUN THE TEACHING CASES
    # -----------------------------------------------------
    run_case("CLEAN DATA", clean_df, clean_config)
    run_case("MISSING ROW / GAP", make_missing_row_case(clean_df), clean_config)
    run_case("DUPLICATE TIMESTAMP", make_duplicate_timestamp_case(clean_df), clean_config)
    run_case("UNORDERED TIMESTAMPS", make_unordered_case(clean_df), clean_config)
    run_case("MISSING OHLC VALUE", make_missing_ohlc_case(clean_df), clean_config)
    run_case("STALE DATA", clean_df, stale_config)


# =========================================================
# SCRIPT ENTRY POINT
# =========================================================

if __name__ == "__main__":
    run_lesson_5_demo()