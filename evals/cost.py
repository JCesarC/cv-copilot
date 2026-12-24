"""What the calls of a run cost, from the usage that `copilot.llm` logs."""

import logging
from dataclasses import dataclass

from copilot.spend import price


@dataclass(frozen=True)
class Spent:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    dollars: float = 0.0

    def __sub__(self, other: "Spent") -> "Spent":
        return Spent(
            self.calls - other.calls,
            self.input_tokens - other.input_tokens,
            self.output_tokens - other.output_tokens,
            self.dollars - other.dollars,
        )


class Meter(logging.Handler):
    """Adds up the calls. `logging` holds a lock around `emit`, so threads can share it."""

    def __init__(self) -> None:
        super().__init__()
        self.spent = Spent()

    def emit(self, record: logging.LogRecord) -> None:
        usage = vars(record)
        if "input_tokens" not in usage:
            return
        input_tokens, output_tokens = usage["input_tokens"], usage["output_tokens"]
        dollars = price(usage["model"], input_tokens, output_tokens)
        self.spent = Spent(
            self.spent.calls + 1,
            self.spent.input_tokens + input_tokens,
            self.spent.output_tokens + output_tokens,
            self.spent.dollars + (float("nan") if dollars is None else dollars),
        )


def start_meter() -> Meter:
    meter = Meter()
    logger = logging.getLogger("copilot.llm")
    logger.addHandler(meter)
    logger.setLevel(logging.INFO)
    return meter


def describe_cost(name: str, spent: Spent) -> str:
    return (
        f"{name:<20} {spent.calls:>3} calls  {spent.input_tokens:>7} input  "
        f"{spent.output_tokens:>7} output  US${spent.dollars:.4f}"
    )
