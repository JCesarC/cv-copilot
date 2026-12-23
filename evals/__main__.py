"""Run the evals against the real model: `uv run python -m evals`. It costs a few cents.

It fails if the model claims something that a posting does not say. The other metrics are reported
and do not fail the run until M2 sets their thresholds (docs/spec.md, sections 9 and 14).
"""

import sys
from concurrent.futures import ThreadPoolExecutor

from anthropic import Anthropic

from copilot.llm import MODEL, LLMError, create_client
from copilot.pipeline.analysis import analyze_posting
from evals.posting_analysis import HEADER, Case, Score, describe, load_cases, score


def main() -> int:
    try:
        client = create_client()
    except LLMError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    def run(case: Case) -> Score | LLMError:
        return run_case(client, case)

    cases = load_cases()
    with ThreadPoolExecutor() as pool:
        results = list(pool.map(run, cases))

    print(f"Posting analysis with {MODEL}, {len(cases)} fictional postings (F1, 1.00 is best)\n")
    print(HEADER)
    total, errors = Score(), 0
    for case, result in zip(cases, results, strict=True):
        if isinstance(result, LLMError):
            errors += 1
            print(f"{case.posting:<26} ERROR {result}")
            continue
        total += result
        print(describe(case.posting, result))
        for problem in result.problems:
            print(f"    {problem}")
    print(describe("TOTAL", total))

    if errors:
        print(f"\nFAILED: {errors} postings without an answer")
    if total.discarded:
        print(f"\nFAILED: {total.discarded} values that the postings do not say")
    return 1 if errors or total.discarded else 0


def run_case(client: Anthropic, case: Case) -> Score | LLMError:
    try:
        return score(case.expected, analyze_posting(client, case.text))
    except LLMError as error:
        return error


if __name__ == "__main__":
    sys.exit(main())
