# M2L6_live_extensions.py

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Literal

import pandas as pd

# Module 1 import:
# We use the Renko engine here to prove that accepted live updates
# still feed the same downstream structure as the historical path.
from M1L1L2L3_renko_engine import RenkoConfig, build_renko_engine

# Module 2 Lesson 2 imports:
# These give us the standard schema path and the Renko handoff helper.
from M2L2_standard_data_schema import (
    normalise_standard_bars,
    prepare_renko_input,
)

# Module 2 Lesson 5 imports:
# We use the validation layer here so the live extension still respects
# the same protection rules as the main data path.
from M2L5_data_validation import (
    DataValidationConfig,
    DataValidationReport,
    validate_standard_bars,
)


# =========================================================
# TYPE DEFINITIONS
# =========================================================

SourceMode = Literal["polling", "streaming"]


# =========================================================
# CONFIG / STATUS OBJECTS
# =========================================================

@dataclass
class LiveExtensionConfig:
    """
    Configuration for the optional live / multi-source extension layer.

    Why this exists:
    - We do not want live-source rules scattered around the lesson.
    - We want one clean place to define:
      - symbol
      - timeframe
      - output timezone
      - heartbeat timeout
      - failover behaviour
    """
    symbol: str
    timeframe: str = "1m"
    output_timezone: str = "UTC"
    heartbeat_timeout_seconds: int = 90
    failover_enabled: bool = True


@dataclass
class SourceHealth:
    """
    Tracks the health status of one source.

    Why this exists:
    - Live feeds can fail quietly.
    - We need to know:
      - when a source last produced an accepted update
      - what the latest data timestamp was
      - how many failures happened in a row
      - whether the source is healthy, stale, or simply missed a cycle
    """
    source_name: str
    source_mode: SourceMode
    priority: int

    last_heartbeat_utc: Optional[pd.Timestamp] = None
    last_data_timestamp_utc: Optional[pd.Timestamp] = None

    consecutive_failures: int = 0
    status: str = "UNKNOWN"
    notes: str = ""


@dataclass
class LiveCycleResult:
    """
    Result of one live processing cycle.

    Why this exists:
    - Each cycle should return a structured result, not just random prints.
    - This makes the lesson easier to inspect and explain.
    """
    cycle_time_utc: pd.Timestamp
    selected_source: Optional[str]
    selected_mode: Optional[SourceMode]
    failover_used: bool

    accepted_df: Optional[pd.DataFrame]
    validation_report: Optional[DataValidationReport]

    message: str
    health_snapshot: dict[str, SourceHealth] = field(default_factory=dict)


# =========================================================
# PRINT HELPERS
# =========================================================

def print_section_title(title: str) -> None:
    """
    Print a clear divider so the console output is easy to read.
    """
    print("=" * 100)
    print(title)
    print("=" * 100)


def print_subtitle(title: str) -> None:
    """
    Smaller divider for nested sections.
    """
    print(title)
    print("-" * len(title))


# =========================================================
# SOURCE ADAPTER BASE CLASS
# =========================================================

class BaseLiveSourceAdapter:
    """
    Base class for live-source adapters.

    Why this exists:
    - We want all sources to follow the same interface.
    - Whether the source is polling or streaming,
      the router should still ask it for the next batch in the same way.
    """

    def __init__(
        self,
        *,
        source_name: str,
        source_mode: SourceMode,
        priority: int,
        source_symbol: str,
    ) -> None:
        self.source_name = source_name
        self.source_mode = source_mode
        self.priority = priority
        self.source_symbol = source_symbol

    def get_next_batch(self, cycle_time_utc: pd.Timestamp) -> Optional[pd.DataFrame]:
        """
        Return the next available raw batch for this cycle.

        Child classes must implement this.
        """
        raise NotImplementedError("Adapters must implement get_next_batch().")


# =========================================================
# MOCK SOURCE ADAPTERS FOR TEACHING
# =========================================================

class MockPollingSourceAdapter(BaseLiveSourceAdapter):
    """
    Teaching version of a polling source.

    Behaviour:
    - Each cycle, it returns the next batch in its list.
    - Once it runs out of batches, it returns None.

    Why this is useful:
    - Polling is usually the easiest first live path to explain.
    - It lets us show scheduled update cycles clearly.
    """

    def __init__(
        self,
        *,
        source_name: str,
        priority: int,
        source_symbol: str,
        batches: list[pd.DataFrame],
    ) -> None:
        super().__init__(
            source_name=source_name,
            source_mode="polling",
            priority=priority,
            source_symbol=source_symbol,
        )
        self._batches = batches
        self._cursor = 0

    def get_next_batch(self, cycle_time_utc: pd.Timestamp) -> Optional[pd.DataFrame]:
        if self._cursor >= len(self._batches):
            return None

        batch = self._batches[self._cursor]
        self._cursor += 1
        return batch.copy()


class MockStreamingSourceAdapter(BaseLiveSourceAdapter):
    """
    Teaching version of a streaming source.

    Behaviour:
    - It simulates a stream buffer by exposing one buffered batch per cycle.
    - This is still simplified, but it is enough to show the architectural difference.

    Why this is useful:
    - The lesson can compare polling vs streaming without needing a real live stream.
    """

    def __init__(
        self,
        *,
        source_name: str,
        priority: int,
        source_symbol: str,
        buffered_batches: list[pd.DataFrame],
    ) -> None:
        super().__init__(
            source_name=source_name,
            source_mode="streaming",
            priority=priority,
            source_symbol=source_symbol,
        )
        self._buffered_batches = buffered_batches
        self._cursor = 0

    def get_next_batch(self, cycle_time_utc: pd.Timestamp) -> Optional[pd.DataFrame]:
        if self._cursor >= len(self._buffered_batches):
            return None

        batch = self._buffered_batches[self._cursor]
        self._cursor += 1
        return batch.copy()


# =========================================================
# HEARTBEAT / HEALTH MONITOR
# =========================================================

class SourceHealthMonitor:
    """
    Tracks source health across processing cycles.

    Why this exists:
    - A source can appear fine and still silently stop updating.
    - We want visible source status after every cycle.
    """

    def __init__(self, heartbeat_timeout_seconds: int) -> None:
        self.heartbeat_timeout_seconds = heartbeat_timeout_seconds
        self._health: dict[str, SourceHealth] = {}

    def register_source(self, source_name: str, source_mode: SourceMode, priority: int) -> None:
        """
        Create an initial health record for a source.
        """
        self._health[source_name] = SourceHealth(
            source_name=source_name,
            source_mode=source_mode,
            priority=priority,
            status="REGISTERED",
        )

    def record_success(
        self,
        *,
        source_name: str,
        cycle_time_utc: pd.Timestamp,
        latest_data_timestamp_utc: pd.Timestamp,
        note: str = "Healthy update accepted.",
    ) -> None:
        """
        Record a successful accepted update.
        """
        health = self._health[source_name]
        health.last_heartbeat_utc = cycle_time_utc
        health.last_data_timestamp_utc = latest_data_timestamp_utc
        health.consecutive_failures = 0
        health.status = "HEALTHY"
        health.notes = note

    def record_failure(
        self,
        *,
        source_name: str,
        cycle_time_utc: pd.Timestamp,
        note: str,
    ) -> None:
        """
        Record a failure for a source in this cycle.
        """
        health = self._health[source_name]
        health.consecutive_failures += 1

        if health.last_heartbeat_utc is None:
            # No successful accepted update has ever been recorded.
            health.status = "NO_DATA_YET"
        else:
            elapsed = cycle_time_utc - health.last_heartbeat_utc
            timeout = pd.Timedelta(seconds=self.heartbeat_timeout_seconds)

            if elapsed > timeout:
                health.status = "STALE"
            else:
                health.status = "MISSED_UPDATE"

        health.notes = note

    def snapshot(self, cycle_time_utc: pd.Timestamp) -> dict[str, SourceHealth]:
        """
        Return a copy of the current source health state.

        Why this exists:
        - We want each cycle result to carry a readable health snapshot
          without mutating the original state accidentally.
        """
        snapshot: dict[str, SourceHealth] = {}
        timeout = pd.Timedelta(seconds=self.heartbeat_timeout_seconds)

        for source_name, health in self._health.items():
            cloned = SourceHealth(
                source_name=health.source_name,
                source_mode=health.source_mode,
                priority=health.priority,
                last_heartbeat_utc=health.last_heartbeat_utc,
                last_data_timestamp_utc=health.last_data_timestamp_utc,
                consecutive_failures=health.consecutive_failures,
                status=health.status,
                notes=health.notes,
            )

            # If a source was previously healthy but now exceeds the timeout,
            # show it as stale in the snapshot.
            if cloned.last_heartbeat_utc is not None:
                elapsed = cycle_time_utc - cloned.last_heartbeat_utc
                if elapsed > timeout and cloned.status == "HEALTHY":
                    cloned.status = "STALE"
                    cloned.notes = "Heartbeat timeout exceeded without a fresh accepted update."

            snapshot[source_name] = cloned

        return snapshot


# =========================================================
# MULTI-SOURCE ROUTER
# =========================================================

class MultiSourceLiveRouter:
    """
    The router is the heart of Lesson 6.

    What it does:
    - checks sources in priority order
    - fetches the next raw batch
    - normalises it into the standard schema
    - validates it
    - records health
    - accepts the first healthy usable batch
    - optionally fails over to a backup source

    Why this matters:
    - This shows how live / multi-source logic can sit on top of the
      existing architecture without changing the internal contract.
    """

    def __init__(
        self,
        *,
        config: LiveExtensionConfig,
        adapters: list[BaseLiveSourceAdapter],
        validation_config: DataValidationConfig,
    ) -> None:
        self.config = config
        self.adapters = sorted(adapters, key=lambda a: a.priority)
        self.validation_config = validation_config
        self.monitor = SourceHealthMonitor(config.heartbeat_timeout_seconds)

        for adapter in self.adapters:
            self.monitor.register_source(
                adapter.source_name,
                adapter.source_mode,
                adapter.priority,
            )

    def process_cycle(self, cycle_time_utc: pd.Timestamp) -> LiveCycleResult:
        """
        Process one update cycle.

        High-level flow:
        1. ask sources in priority order for the next batch
        2. if a source has no batch, record a failure / miss
        3. if a source returns raw data, standardise it
        4. validate the standardised batch
        5. if valid, accept it and stop
        6. otherwise continue to failover source if enabled
        """
        cycle_time_utc = pd.Timestamp(cycle_time_utc)

        if cycle_time_utc.tzinfo is None:
            cycle_time_utc = cycle_time_utc.tz_localize("UTC")
        else:
            cycle_time_utc = cycle_time_utc.tz_convert("UTC")

        for adapter in self.adapters:
            # -------------------------------------------------
            # STEP 1: ASK THIS SOURCE FOR ITS NEXT RAW BATCH
            # -------------------------------------------------
            raw_batch = adapter.get_next_batch(cycle_time_utc)

            # If the source returned nothing this cycle, record that and move on.
            if raw_batch is None or raw_batch.empty:
                self.monitor.record_failure(
                    source_name=adapter.source_name,
                    cycle_time_utc=cycle_time_utc,
                    note="No update batch available this cycle.",
                )

                if not self.config.failover_enabled:
                    break

                continue

            try:
                # -------------------------------------------------
                # STEP 2: NORMALISE THE RAW BATCH
                # -------------------------------------------------
                # Important architecture rule:
                # even live updates must still pass through the same schema layer.
                standardised_df = normalise_standard_bars(
                    raw_df=raw_batch,
                    symbol=self.config.symbol,
                    timeframe=self.config.timeframe,
                    provider=adapter.source_name,
                    source_symbol=adapter.source_symbol,
                    output_timezone=self.config.output_timezone,
                )

                # -------------------------------------------------
                # STEP 3: VALIDATE THE STANDARDISED BATCH
                # -------------------------------------------------
                report = validate_standard_bars(standardised_df, self.validation_config)

                if not report.passed:
                    self.monitor.record_failure(
                        source_name=adapter.source_name,
                        cycle_time_utc=cycle_time_utc,
                        note=(
                            f"Validation failed: "
                            f"{report.error_count} errors, {report.warning_count} warnings."
                        ),
                    )

                    if not self.config.failover_enabled:
                        return LiveCycleResult(
                            cycle_time_utc=cycle_time_utc,
                            selected_source=None,
                            selected_mode=None,
                            failover_used=False,
                            accepted_df=None,
                            validation_report=report,
                            message="Primary source update rejected and failover disabled.",
                            health_snapshot=self.monitor.snapshot(cycle_time_utc),
                        )

                    continue

                # -------------------------------------------------
                # STEP 4: RECORD SUCCESS
                # -------------------------------------------------
                latest_ts = pd.Timestamp(standardised_df.index.max())

                if latest_ts.tzinfo is None:
                    latest_ts = latest_ts.tz_localize("UTC")
                else:
                    latest_ts = latest_ts.tz_convert("UTC")

                self.monitor.record_success(
                    source_name=adapter.source_name,
                    cycle_time_utc=cycle_time_utc,
                    latest_data_timestamp_utc=latest_ts,
                )

                return LiveCycleResult(
                    cycle_time_utc=cycle_time_utc,
                    selected_source=adapter.source_name,
                    selected_mode=adapter.source_mode,
                    failover_used=(adapter.priority > 1),
                    accepted_df=standardised_df,
                    validation_report=report,
                    message="Accepted update batch.",
                    health_snapshot=self.monitor.snapshot(cycle_time_utc),
                )

            except Exception as exc:
                # This catches:
                # - bad raw batches
                # - normalisation failures
                # - unexpected source processing issues
                self.monitor.record_failure(
                    source_name=adapter.source_name,
                    cycle_time_utc=cycle_time_utc,
                    note=f"Adapter or normalisation failure: {exc}",
                )

                if not self.config.failover_enabled:
                    break

        # If no source succeeded this cycle, return a failed cycle result.
        return LiveCycleResult(
            cycle_time_utc=cycle_time_utc,
            selected_source=None,
            selected_mode=None,
            failover_used=False,
            accepted_df=None,
            validation_report=None,
            message="No source delivered an accepted batch this cycle.",
            health_snapshot=self.monitor.snapshot(cycle_time_utc),
        )


# =========================================================
# LIVE STATE MERGE
# =========================================================

def merge_live_batches(
    existing_df: Optional[pd.DataFrame],
    new_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Merge an accepted live batch into the cumulative state.

    Why this exists:
    - The live router works one batch at a time.
    - The Renko engine needs the cumulative standardised history,
      not just the latest fragment.

    Important:
    - After merging, we sort and de-duplicate timestamps.
    """
    if existing_df is None or existing_df.empty:
        output = new_df.copy()
        output = output.sort_index()
        output = output[~output.index.duplicated(keep="last")]
        return output

    output = pd.concat([existing_df, new_df], axis=0)
    output = output.sort_index()
    output = output[~output.index.duplicated(keep="last")]

    return output


# =========================================================
# OUTPUT / INSPECTION HELPERS
# =========================================================

def print_health_snapshot(snapshot: dict[str, SourceHealth]) -> None:
    """
    Print a readable source-health summary.
    """
    print("SOURCE HEALTH SNAPSHOT")
    print("----------------------")
    for source_name, health in snapshot.items():
        print(f"{source_name}:")
        print(f"  mode: {health.source_mode}")
        print(f"  priority: {health.priority}")
        print(f"  status: {health.status}")
        print(f"  last_heartbeat_utc: {health.last_heartbeat_utc}")
        print(f"  last_data_timestamp_utc: {health.last_data_timestamp_utc}")
        print(f"  consecutive_failures: {health.consecutive_failures}")
        print(f"  notes: {health.notes}")
    print()


def print_cycle_result(result: LiveCycleResult) -> None:
    """
    Print the outcome of one cycle.
    """
    print(f"message: {result.message}")
    print(f"selected_source: {result.selected_source}")
    print(f"selected_mode: {result.selected_mode}")
    print(f"failover_used: {result.failover_used}")

    if result.validation_report is not None:
        print(f"validation_passed: {result.validation_report.passed}")
        print(f"validation_errors: {result.validation_report.error_count}")
        print(f"validation_warnings: {result.validation_report.warning_count}")

    if result.accepted_df is not None:
        print()
        print("ACCEPTED UPDATE BATCH")
        print(result.accepted_df)

    print()
    print_health_snapshot(result.health_snapshot)


def print_running_renko_state(cumulative_df: pd.DataFrame) -> None:
    """
    Print the cumulative state and the resulting Renko summary.

    Why this exists:
    - The student needs to see that accepted live updates are feeding
      the same Renko build path as the historical workflow.
    """
    renko_ready = prepare_renko_input(cumulative_df)

    renko_config = RenkoConfig(
        brick_size=0.50,
        reversal_bricks=2,
        confirmation_timeframe="1-minute-close",
        price_column="Close",
        require_bar_close_confirmation=True,
    )

    renko_df = build_renko_engine(renko_ready, renko_config)

    print("CUMULATIVE STATE")
    print("----------------")
    print(f"accepted_market_rows: {len(cumulative_df)}")
    print(f"renko_rows: {len(renko_df)}")

    if not renko_df.empty:
        preview_cols = [
            "BrickTime",
            "BrickOpen",
            "BrickClose",
            "Direction",
            "BrickIndex",
            "IsReversal",
        ]
        preview_cols = [col for col in preview_cols if col in renko_df.columns]
        print(renko_df[preview_cols].tail(10))
    else:
        print("No Renko bricks yet.")

    print()


def describe_live_extension_layer() -> str:
    """
    Print a simple teaching summary at the start of the lesson.

    This helps students understand the purpose of the extension layer
    before they watch the runtime behaviour.
    """
    return """
LIVE EXTENSION LAYER — REFERENCE TEACHING NOTES
===============================================

WHAT THIS LAYER DOES
--------------------
This layer shows how optional live or multi-source behaviour can be added
without breaking the main Module 2 interface.

It keeps:
- one standard schema
- one validation layer
- one downstream handoff format

WHAT IT DOES NOT DO
-------------------
It does not replace the reference historical build.
It does not justify skipping schema discipline, session handling, or validation.

POLLING VS STREAMING
--------------------
Polling:
- bot asks for updates on a schedule
- easier to reason about
- good first live path

Streaming:
- source pushes update events
- lower latency
- more stateful
- better treated as an advanced extension

HEARTBEAT MONITORING
--------------------
Every source should be tracked for:
- last successful accepted update
- last known data timestamp
- repeated failures
- stale heartbeat behaviour

MULTI-SOURCE RULE
-----------------
Additional sources are adapters, not excuses to leak provider-specific logic
across the whole project.

BOTTOM LINE
-----------
The extension layer should sit on top of a trustworthy historical core.
""".strip()


# =========================================================
# TEACHING DATA BUILDERS
# =========================================================

def make_raw_batch(
    start_utc: str,
    close_values: list[float],
) -> pd.DataFrame:
    """
    Build one clean provider-style raw batch.

    We deliberately use lower-case OHLCV names and a DatetimeIndex
    so the batch still has to pass through the schema layer.
    """
    index = pd.date_range(start=start_utc, periods=len(close_values), freq="min", tz="UTC")

    raw_df = pd.DataFrame(
        {
            "open": close_values,
            "high": [round(x + 0.08, 4) for x in close_values],
            "low": [round(x - 0.08, 4) for x in close_values],
            "close": close_values,
            "volume": [1000 + (i * 50) for i in range(len(close_values))],
        },
        index=index,
    )

    return raw_df


def make_broken_raw_batch_missing_close(start_utc: str, open_values: list[float]) -> pd.DataFrame:
    """
    Build a deliberately broken raw batch with no close column.

    Why this exists:
    - It gives the lesson one clear source failure / normalisation failure example.
    - That lets us show failover happening for a good reason.
    """
    index = pd.date_range(start=start_utc, periods=len(open_values), freq="min", tz="UTC")

    raw_df = pd.DataFrame(
        {
            "open": open_values,
            "high": [round(x + 0.08, 4) for x in open_values],
            "low": [round(x - 0.08, 4) for x in open_values],
            # deliberately omit "close"
            "volume": [900 + (i * 25) for i in range(len(open_values))],
        },
        index=index,
    )

    return raw_df


# =========================================================
# MAIN LESSON DEMO
# =========================================================

def run_lesson_6_demo() -> None:
    """
    Main runnable lesson function.

    Teaching flow:
    1. explain the extension layer
    2. build a primary polling source
    3. build a backup streaming source
    4. route update cycles through the live router
    5. inspect source health each cycle
    6. merge accepted updates into cumulative state
    7. feed cumulative state into Renko
    """
    print_section_title("LESSON 6 — LIVE AND MULTI-SOURCE EXTENSIONS DEMO")

    print(describe_live_extension_layer())
    print()
    print(
        "This lesson shows how live and multi-source behaviour can be layered on top of\n"
        "the existing Module 2 architecture without changing the internal schema.\n"
        "We will use one primary polling source, one backup streaming-style source,\n"
        "a heartbeat monitor, validation on incoming batches, and controlled failover."
    )
    print()

    # -----------------------------------------------------
    # STEP 1: BUILD PRIMARY SOURCE BATCHES
    # -----------------------------------------------------
    # The primary source gives us:
    # - one good batch
    # - one more good batch
    # - one broken batch that should fail
    # This lets the lesson show both normal operation and failover.
    primary_batches = [
        make_raw_batch("2026-01-05 14:30:00+00:00", [100.0, 100.4]),
        make_raw_batch("2026-01-05 14:32:00+00:00", [100.9, 101.3]),
        make_broken_raw_batch_missing_close("2026-01-05 14:34:00+00:00", [101.2, 100.8]),
    ]

    # -----------------------------------------------------
    # STEP 2: BUILD BACKUP SOURCE BATCHES
    # -----------------------------------------------------
    # The backup source is the failover path.
    backup_buffered_batches = [
        make_raw_batch("2026-01-05 14:34:00+00:00", [100.7, 100.1]),
        make_raw_batch("2026-01-05 14:36:00+00:00", [99.6, 100.2]),
        make_raw_batch("2026-01-05 14:38:00+00:00", [100.8, 101.4]),
    ]

    primary_adapter = MockPollingSourceAdapter(
        source_name="PRIMARY_POLLING_SOURCE",
        priority=1,
        source_symbol="SPY",
        batches=primary_batches,
    )

    backup_adapter = MockStreamingSourceAdapter(
        source_name="BACKUP_STREAMING_SOURCE",
        priority=2,
        source_symbol="SPY",
        buffered_batches=backup_buffered_batches,
    )

    # -----------------------------------------------------
    # STEP 3: BUILD ROUTER CONFIG
    # -----------------------------------------------------
    live_config = LiveExtensionConfig(
        symbol="SPY",
        timeframe="1m",
        output_timezone="UTC",
        heartbeat_timeout_seconds=70,
        failover_enabled=True,
    )

    # For this demo, we keep validation practical and focused.
    # We care about:
    # - ordering
    # - duplicates
    # - missing OHLC
    #
    # We turn off missing-row detection here because the live demo
    # is about routing / acceptance / failover rather than historical gap analysis.
    validation_config = DataValidationConfig(
        expected_timeframe="1m",
        detect_missing_rows=False,
        detect_duplicates=True,
        detect_ordering=True,
        detect_missing_ohlc=True,
        detect_staleness=False,
        fail_on_warning=False,
    )

    router = MultiSourceLiveRouter(
        config=live_config,
        adapters=[primary_adapter, backup_adapter],
        validation_config=validation_config,
    )

    # The cumulative state represents the accepted standardised history so far.
    cumulative_df: Optional[pd.DataFrame] = None

    # These cycle times simulate repeated update checks.
    cycle_times = [
        pd.Timestamp("2026-01-05 14:31:00+00:00"),
        pd.Timestamp("2026-01-05 14:33:00+00:00"),
        pd.Timestamp("2026-01-05 14:35:00+00:00"),
        pd.Timestamp("2026-01-05 14:37:00+00:00"),
        pd.Timestamp("2026-01-05 14:39:00+00:00"),
    ]

    # -----------------------------------------------------
    # STEP 4: RUN THE LIVE CYCLES
    # -----------------------------------------------------
    for cycle_number, cycle_time in enumerate(cycle_times, start=1):
        print_section_title(f"CYCLE {cycle_number} | {cycle_time}")

        result = router.process_cycle(cycle_time)
        print_cycle_result(result)

        # If a source delivered an accepted batch, merge it into the cumulative state.
        if result.accepted_df is not None:
            cumulative_df = merge_live_batches(cumulative_df, result.accepted_df)
            print_running_renko_state(cumulative_df)
        else:
            print("No accepted batch this cycle. Cumulative state unchanged.\n")


# =========================================================
# SCRIPT ENTRY POINT
# =========================================================

if __name__ == "__main__":
    run_lesson_6_demo()