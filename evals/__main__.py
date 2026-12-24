"""Run the evals against the real model: `uv run python -m evals`. It costs well under a dollar.

It fails if the analysis claims something that a posting does not say, if a project passes for work
experience, or if the judge accepts a line that its fact does not support. The other metrics are
reported and do not fail the run until M2 sets their thresholds (docs/spec.md, sections 9 and 14).
"""

import sys
from concurrent.futures import ThreadPoolExecutor

from anthropic import Anthropic

from copilot.llm import MODEL, LLMError, create_client
from copilot.pipeline.analysis import analyze_posting
from copilot.pipeline.graph import tailor
from evals.coverage import describe_coverage, run_coverage
from evals.posting_analysis import HEADER, Case, Score, describe, load_cases, score
from evals.sample import load_sample_profile, tailoring_input
from evals.tailoring import POSTING, describe_judge, describe_result, run_judge


def main() -> int:
    try:
        client = create_client()
    except LLMError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    # Both always run, so that one failure does not hide the other.
    results = [check_analysis(client), check_tailoring(client)]
    return 0 if all(results) else 1


def check_analysis(client: Anthropic) -> bool:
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
    return not (errors or total.discarded)


def check_tailoring(client: Anthropic) -> bool:
    print(f"\nTailoring with {MODEL}, on the fictional profile\n")
    profile = load_sample_profile()
    case = next(case for case in load_cases() if case.posting == POSTING)
    given = tailoring_input(case, profile)
    try:
        covered = run_coverage(client, profile)
        for text in describe_coverage(covered):
            print(text)
        judged = run_judge(client, profile)
        for text in describe_judge(judged):
            print(text)
        for text in describe_result(given, tailor(client, given), profile):
            print(text)
    except LLMError as error:
        print(f"\nFAILED: {error}")
        return False
    if covered.overstated:
        print(f"\nFAILED: {len(covered.overstated)} requirements with more support than they have")
    if judged.missed:
        print(f"\nFAILED: the judge accepted {len(judged.missed)} unsupported lines")
    return not (covered.overstated or judged.missed)


def run_case(client: Anthropic, case: Case) -> Score | LLMError:
    try:
        return score(case.expected, analyze_posting(client, case.text))
    except LLMError as error:
        return error


if __name__ == "__main__":
    sys.exit(main())
