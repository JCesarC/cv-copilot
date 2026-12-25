"""Score the selection against the public golden cases: `uv run python -m evals.golden`.

It calls no model: each case keeps its coverage (docs/spec.md, section 9).
"""

from copilot.domain import Language, Section
from copilot.pipeline.golden import CaseScore, load_case, score_case
from copilot.pipeline.roles import role_from_title
from evals.posting_analysis import ROOT
from evals.sample import load_sample_profile

FOLDER = ROOT / "evals" / "golden"


def score_public_cases() -> dict[str, CaseScore]:
    profile = load_sample_profile(FOLDER / "profile.toml")
    scores = {}
    for path in sorted((FOLDER / "cases").glob("*.toml")):
        case = load_case(path)
        role = case.role or role_from_title(case.title)
        scores[path.stem] = score_case(
            case,
            facts=tuple(profile.facts.values()),
            variants=profile.variants,
            summary=profile.role_text(Section.SUMMARY, role, Language.EN),
        )
    return scores


def main() -> None:
    profile = load_sample_profile(FOLDER / "profile.toml")
    scores = score_public_cases()
    for name, score in scores.items():
        print(f"{name:<32} precision {score.precision:.2f}  recall {score.recall:.2f}")
        for label, ids in (("missed", score.missed), ("extra", score.extra)):
            for id_ in ids:
                print(f"    {label}: {profile.key(id_)}")
    precision = sum(score.precision for score in scores.values()) / len(scores)
    recall = sum(score.recall for score in scores.values()) / len(scores)
    print(f"{'TOTAL':<32} precision {precision:.2f}  recall {recall:.2f}")


if __name__ == "__main__":
    main()
