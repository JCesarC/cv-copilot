"""What the model calls cost: a price list and a local ledger (docs/spec.md, section 11).

The ledger is a file and not a table, so that it can be written without a database, as the evals
do. It holds no posting, fact or CV text.
"""

import logging
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ValidationError

LEDGER = Path("private/spend.jsonl")

PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-opus-5-6": (4.00, 20.00),
}
"""US dollars per million input and output tokens. Haiku costs more over 100K tokens a prompt,
which these prompts are far from. https://platform.claude.com/docs/en/about-claude/pricing"""


class Call(BaseModel):
    """One line of the ledger."""

    at: datetime
    command: str
    model: str
    input_tokens: int
    output_tokens: int
    usd: float | None
    """At the price of that day. None for a model that is not in the price list."""


def price(model: str, input_tokens: int, output_tokens: int) -> float | None:
    if model not in PRICES:
        return None
    input_price, output_price = PRICES[model]
    return (input_tokens * input_price + output_tokens * output_price) / 1_000_000


class _Recorder(logging.Handler):
    """Appends a line for each call. `logging` locks around `emit`, so threads can share it."""

    def __init__(self, command: str, path: Path) -> None:
        super().__init__()
        self.command = command
        self.path = path

    def emit(self, record: logging.LogRecord) -> None:
        usage = vars(record)
        if "input_tokens" not in usage:
            return
        try:
            call = Call(
                at=datetime.now().astimezone(),
                command=self.command,
                model=usage["model"],
                input_tokens=usage["input_tokens"],
                output_tokens=usage["output_tokens"],
                usd=price(usage["model"], usage["input_tokens"], usage["output_tokens"]),
            )
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as ledger:
                ledger.write(call.model_dump_json() + "\n")
        except OSError:
            # The answer is already paid for: a ledger that cannot be written must not lose it.
            self.handleError(record)


def record(command: str) -> Callable[[], None]:
    """Write every model call to the ledger, until the returned function is called."""
    recorder = _Recorder(command, LEDGER)
    logger = logging.getLogger("copilot.llm")
    logger.addHandler(recorder)
    logger.setLevel(logging.INFO)
    return lambda: logger.removeHandler(recorder)


def read_ledger(path: Path) -> list[Call]:
    if not path.exists():
        return []
    calls = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        try:
            calls.append(Call.model_validate_json(line))
        except ValidationError as error:
            raise ValueError(f"{path}, line {number} is not a recorded call") from error
    return calls


def describe_spend(calls: Sequence[Call]) -> list[str]:
    """One row for each day, command and model, and the total."""
    if not calls:
        return ["No model calls recorded yet."]
    groups: dict[tuple[str, str, str], list[Call]] = {}
    for call in calls:
        day = call.at.date().isoformat()
        groups.setdefault((day, call.command, call.model), []).append(call)
    header = f"{'day':<10}  {'command':<10}  {'model':<18} {'calls':>5} {'input':>9} {'output':>9}"
    rows = [
        f"{day:<10}  {command:<10}  {model:<18} {_totals(group)}"
        for (day, command, model), group in sorted(groups.items())
    ]
    lines = [f"{header}  {'US$':>8}", *rows, f"{'TOTAL':<42} {_totals(calls)}"]
    if any(call.usd is None for call in calls):
        lines.append("Calls of a model without a price are not in the US$ column.")
    return lines


def _totals(calls: Iterable[Call]) -> str:
    calls = list(calls)
    return (
        f"{len(calls):>5} {sum(call.input_tokens for call in calls):>9} "
        f"{sum(call.output_tokens for call in calls):>9}  "
        f"{sum(call.usd or 0 for call in calls):>8.4f}"
    )
