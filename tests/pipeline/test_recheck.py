"""The shared re-check of a finished CV, over the graph's own helpers."""

from fake_model import Line
from test_graph import APPROVED, FITS, model, pipeline_line, rewrite, run

from copilot.pipeline.recheck import broken_rules, rejected_rewrites


def test_a_rewrite_the_model_rejects_when_judged_again_is_reported() -> None:
    shorter = "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day."
    judged = 0

    def judge(line: Line) -> str | None:
        nonlocal judged
        if line["text"] == APPROVED:
            return "Unclear."
        if line["text"] == shorter:
            judged += 1
            return None if judged == 1 else "Changed."
        return None

    fake = model(draft=rewrite(shorter), judge=judge)

    result = run(fake, FITS)

    assert pipeline_line(result).text == shorter
    assert list(broken_rules(FITS, result)) == []
    assert list(rejected_rewrites(fake.server().client(), FITS, result)) == [
        f"meaning: Changed.: {shorter}"
    ]
