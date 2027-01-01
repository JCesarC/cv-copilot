"""Run the evals against the real model: `uv run python -m evals`.

It fails if the analysis claims something that a posting does not say, if a requirement gets more
support than the facts give, if the judge accepts a line that its fact does not support, or if a CV
for a fictional posting makes a claim without support. The other metrics are reported and do not
fail the run until M2 sets their thresholds (docs/spec.md, sections 9 and 14).
"""

import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from anthropic import Anthropic

from copilot import spend
from copilot.demo.sample import SampleProfile
from copilot.llm import MODEL, LLMError, create_client, current_mode, review_call
from copilot.pipeline.analysis import analyze_posting
from evals.cost import Meter, describe_cost, start_meter
from evals.coverage import describe_coverage, run_coverage
from evals.posting_analysis import HEADER, Case, Score, describe, load_cases, score
from evals.sample import load_sample_profile
from evals.sample_set import HEADER as HEADER_RUNS
from evals.sample_set import Run, RunScore, describe_run, load_runs, run_sample
from evals.tailoring import describe_judge, run_judge


def main() -> int:
    try:
        client = create_client()
    except LLMError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    profile = load_sample_profile()
    meter = start_meter()
    spend.record("evals")
    costs: list[str] = []
    # All of them always run, so that one failure does not hide another.
    results = [
        measured(meter, costs, "Posting analysis", lambda: check_analysis(client)),
        measured(meter, costs, "Labeled cases", lambda: check_labels(client, profile)),
        measured(meter, costs, "Whole CVs", lambda: check_sample_set(client, profile)),
    ]
    print(f"\nCost of this run with {models()}\n")
    print("\n".join([*costs, describe_cost("TOTAL", meter.spent)]))
    return 0 if all(results) else 1


def measured(meter: Meter, costs: list[str], name: str, check: Callable[[], bool]) -> bool:
    before = meter.spent
    passed = check()
    costs.append(describe_cost(name, meter.spent - before))
    return passed


def models() -> str:
    reviewer = review_call("", economy_rules="").model
    return f"{MODEL} (mode {current_mode()}: coverage and judge with {reviewer})"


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


def check_labels(client: Anthropic, profile: SampleProfile) -> bool:
    print(f"\nLabeled cases with {models()}, on the fictional profile\n")
    try:
        covered = run_coverage(client, profile)
        for text in describe_coverage(covered):
            print(text)
        judged = run_judge(client, profile)
        for text in describe_judge(judged):
            print(text)
    except LLMError as error:
        print(f"\nFAILED: {error}")
        return False
    if covered.overstated:
        print(f"\nFAILED: {len(covered.overstated)} requirements with more support than they have")
    if judged.missed:
        print(f"\nFAILED: the judge accepted {len(judged.missed)} unsupported lines")
    return not (covered.overstated or judged.missed)


def check_sample_set(client: Anthropic, profile: SampleProfile) -> bool:
    def run(item: Run) -> RunScore | LLMError:
        return run_sample(client, profile, item)

    runs = load_runs()
    with ThreadPoolExecutor() as pool:
        results = list(pool.map(run, runs))

    print(f"\nWhole pipeline with {models()}, {len(runs)} CVs for the fictional postings\n")
    print(HEADER_RUNS)
    scores = []
    for item, result in zip(runs, results, strict=True):
        if isinstance(result, LLMError):
            print(f"{item.name:<32} ERROR {result}")
            continue
        scores.append(result)
        for text in describe_run(result):
            print(text)

    right = sum(score.right_statuses for score in scores)
    total = sum(len(score.result.coverage) for score in scores)
    unsupported = sum(len(score.unsupported) for score in scores)
    overstated = sum(len(score.overstated) for score in scores)
    if total:
        print(f"\nCoverage accuracy {right / total:.2f}, unsupported claims {unsupported}")
    if errors := len(runs) - len(scores):
        print(f"\nFAILED: {errors} CVs without an answer")
    if unsupported:
        print(f"\nFAILED: {unsupported} claims that no fact supports")
    if overstated:
        print(f"\nFAILED: {overstated} requirements with more support than they have")
    return not (errors or unsupported or overstated)


def run_case(client: Anthropic, case: Case) -> Score | LLMError:
    try:
        return score(case.expected, analyze_posting(client, case.text))
    except LLMError as error:
        return error


if __name__ == "__main__":
    sys.exit(main())
