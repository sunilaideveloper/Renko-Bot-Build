from __future__ import annotations

from dataclasses import dataclass, asdict
import json


@dataclass
class ModuleAssemblyRecord:
    module_name: str
    component_name: str
    status: str
    renko_type: str
    source_timeframe: str
    confirmation_rule: str
    block_size_method: str
    selected_speed_profile: str
    selected_block_size: float | None
    tick_size_handling: str
    reversal_rule: str
    recalculation_cadence: str
    output_schema_summary: list[str]
    extension_path: str
    notes: str


MODULE_1_RENKO_RECORD = ModuleAssemblyRecord(
    module_name="Module 1",
    component_name="Renko Engine",
    status="COMPLETE",
    renko_type="fixed_size",
    source_timeframe="1-minute",
    confirmation_rule="1-minute-close-confirmation",
    block_size_method="volatility-block-size-tool",
    selected_speed_profile="to-be-selected-per-market",
    selected_block_size=None,
    tick_size_handling="round-to-valid-market-tick",
    reversal_rule="explicit-reversal-bricks-threshold",
    recalculation_cadence="evaluate-on-completed-1-minute-bars",
    output_schema_summary=[
        "BrickTime",
        "BrickOpen",
        "BrickClose",
        "Direction",
        "BrickIndex",
        "SourceBarTime",
        "ConfirmedPrice",
        "IsReversal",
        "BrickSize",
        "ReversalBricks",
        "ConfirmationMethod",
        "BarCloseConfirmed",
    ],
    extension_path="ATR-based and tick-based variants may be explored later as controlled extensions, not silent replacements.",
    notes="Module 1 establishes the reference Renko build used throughout the course.",
)


def print_module_record(record: ModuleAssemblyRecord):
    print("BOT ASSEMBLY MATRIX — MODULE RECORD")
    print("-----------------------------------")
    for key, value in asdict(record).items():
        print(f"{key}: {value}")


def export_module_record_json(record: ModuleAssemblyRecord) -> str:
    return json.dumps(asdict(record), indent=2)


if __name__ == "__main__":
    print_module_record(MODULE_1_RENKO_RECORD)

    print("\nJSON EXPORT")
    print("-----------")
    print(export_module_record_json(MODULE_1_RENKO_RECORD))