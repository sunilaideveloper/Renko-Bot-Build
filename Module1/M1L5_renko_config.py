from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RenkoMethodConfig:
    renko_type: str
    block_selection_method: str
    confirmation_method: str
    source_timeframe: str
    extension_path_allowed: bool
    course_reference_build: bool


COURSE_RENKO_METHOD = RenkoMethodConfig(
    renko_type="fixed_size",
    block_selection_method="volatility_block_size_tool",
    confirmation_method="1-minute-close",
    source_timeframe="1-minute",
    extension_path_allowed=True,
    course_reference_build=True,
)


def describe_course_renko_method() -> str:
    return (
        f"Renko type: {COURSE_RENKO_METHOD.renko_type}\n"
        f"Block selection method: {COURSE_RENKO_METHOD.block_selection_method}\n"
        f"Confirmation method: {COURSE_RENKO_METHOD.confirmation_method}\n"
        f"Source timeframe: {COURSE_RENKO_METHOD.source_timeframe}\n"
        f"Extensions allowed later: {COURSE_RENKO_METHOD.extension_path_allowed}\n"
        f"Course reference build: {COURSE_RENKO_METHOD.course_reference_build}"
    )


if __name__ == "__main__":
    print("Course Renko reference path")
    print("---------------------------")
    print(describe_course_renko_method())