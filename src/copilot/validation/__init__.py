"""Validation of CV lines (docs/spec.md, section 7): the deterministic rules and the LLM judge."""

from copilot.validation.judge import judge_lines
from copilot.validation.lines import (
    check_summary,
    check_variant,
    validate_cv_line,
    validate_line,
)

__all__ = ["check_summary", "check_variant", "judge_lines", "validate_cv_line", "validate_line"]
