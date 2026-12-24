"""Calls to the Anthropic API that return a typed answer."""

import logging
import os
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

import anthropic
from anthropic import Anthropic, transform_schema
from pydantic import BaseModel, ValidationError

MODEL = "claude-haiku-5-5"
"""The cheapest model that passes the evals (docs/adr/0011)."""
LARGER_MODEL = "claude-sonnet-5-6"
"""For a step that does not pass the evals with `MODEL`."""
MODE_VARIABLE = "COPILOT_MODELS"
MAX_TOKENS = 16_000

logger = logging.getLogger(__name__)

type Effort = Literal["low", "medium", "high", "xhigh", "max"]


class LLMError(RuntimeError):
    """The model gave no usable answer."""


class Mode(StrEnum):
    """Which models review a CV: the coverage and the judge (docs/adr/0014)."""

    QUALITY = "quality"
    ECONOMY = "economy"


@dataclass(frozen=True)
class ReviewCall:
    model: str
    effort: Effort
    system: str


def current_mode() -> Mode:
    value = os.environ.get(MODE_VARIABLE) or Mode.ECONOMY
    try:
        return Mode(value)
    except ValueError as error:
        choices = " or ".join(mode.value for mode in Mode)
        raise LLMError(f"{MODE_VARIABLE} is {value!r}: use {choices}") from error


def review_call(system: str, *, economy_rules: str, mode: Mode | None = None) -> ReviewCall:
    """How to ask for a review. The small model thinks longer and gets rules of its own."""
    if (mode or current_mode()) is Mode.ECONOMY:
        return ReviewCall(MODEL, "high", f"{system}\n\n{economy_rules}")
    return ReviewCall(LARGER_MODEL, "medium", system)


def create_client() -> Anthropic:
    """Use the credentials of the environment: ANTHROPIC_API_KEY or an `ant auth login` session."""
    try:
        client = Anthropic()
    except anthropic.AnthropicError as error:
        raise LLMError(f"unusable Anthropic credentials: {error}") from error
    if client.api_key is None and client.auth_token is None and client.credentials is None:
        raise LLMError("no Anthropic credentials: set ANTHROPIC_API_KEY (see .env.example)")
    return client


def generate[T: BaseModel](
    client: Anthropic,
    *,
    system: str,
    prompt: str,
    output: type[T],
    effort: Effort = "medium",
    model: str = MODEL,
) -> T:
    """Ask for an answer with the shape of `output`.

    The schema guarantees the shape and nothing else. Whether the answer is true is for the caller
    to check.
    """
    try:
        # Not `messages.parse`: it reads the JSON before the stop reason, so a refusal or an answer
        # that was cut short would be reported as invalid JSON.
        message = client.messages.create(
            model=model,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={
                "effort": effort,
                "format": {"type": "json_schema", "schema": transform_schema(output)},
            },
        )
    except anthropic.AuthenticationError as error:
        raise LLMError("the Anthropic API rejected the credentials") from error
    except anthropic.AnthropicError as error:
        raise LLMError(f"the Anthropic API call failed: {error}") from error

    # Logged before the answer is checked: an answer that is thrown away is billed too.
    logger.info(
        "model call",
        extra={
            "model": message.model,
            "input_tokens": message.usage.input_tokens,
            "output_tokens": message.usage.output_tokens,
        },
    )
    if message.stop_reason != "end_turn":
        raise LLMError(f"the model did not finish its answer: {message.stop_reason}")
    answer = next((block.text for block in reversed(message.content) if block.type == "text"), "")
    try:
        return output.model_validate_json(answer)
    except ValidationError as error:
        raise LLMError(f"the model gave an invalid answer: {error}") from error
