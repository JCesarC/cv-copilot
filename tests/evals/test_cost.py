import logging

from anthropic_stub import StubServer
from pydantic import BaseModel

from copilot.llm import MODEL, generate
from copilot.spend import PRICES
from evals.cost import start_meter


class Answer(BaseModel):
    word: str


def test_every_call_is_counted_at_the_price_of_its_model() -> None:
    meter = start_meter()
    client = StubServer(answer={"word": "yes"}).client()

    for _ in range(2):
        generate(client, system="Rules", prompt="Question", output=Answer)

    input_price, output_price = PRICES[MODEL]
    assert (meter.spent.calls, meter.spent.input_tokens, meter.spent.output_tokens) == (2, 2, 2)
    assert meter.spent.dollars == 2 * (input_price + output_price) / 1_000_000
    logging.getLogger("copilot.llm").removeHandler(meter)
