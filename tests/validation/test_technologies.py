import pytest
from fact_factories import make_fact, make_line

from copilot.domain import LineRule, Technology
from copilot.validation.technologies import check_technologies

KUBERNETES = Technology(name="Kubernetes", aliases=("K8s",))
KNOWN = (
    KUBERNETES,
    Technology(name="PostgreSQL", aliases=("Postgres",)),
    Technology(name="React"),
    Technology(name="React Native"),
    Technology(name="Spark"),
    Technology(name="Go", aliases=("Golang",)),
)


@pytest.mark.parametrize(
    "text",
    [
        "Moved the workers to Kubernetes",
        "Moved the workers to K8s",
        "Moved the workers to kubernetes",
        "Moved the workers, ready to go live",
    ],
)
def test_technology_of_the_fact_passes_under_any_of_its_names(text: str) -> None:
    fact = make_fact(technologies=(KUBERNETES,))

    assert check_technologies(make_line(text, fact), [fact], KNOWN) is None


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Moved the workers to Go", "Go"),
        ("Migrated the billing data to postgres", "postgres"),
        ("Kubernetes and Spark in production", "Spark"),
    ],
)
def test_technology_of_another_fact_is_rejected(text: str, name: str) -> None:
    fact = make_fact(technologies=(KUBERNETES,))

    rejection = check_technologies(make_line(text, fact), [fact], KNOWN)

    assert rejection is not None
    assert rejection.rule is LineRule.TECHNOLOGIES
    assert rejection.reason.endswith(f": {name}")


def test_technology_named_only_in_the_summary_is_supported() -> None:
    fact = make_fact(summary="Moved billing to Postgres")

    assert check_technologies(make_line("Moved to PostgreSQL", fact), [fact], KNOWN) is None


def test_longer_name_does_not_support_the_shorter_one() -> None:
    fact = make_fact(summary="Built the app with React Native")

    assert check_technologies(make_line("Built it with React", fact), [fact], KNOWN) is not None


def test_organization_named_like_a_technology() -> None:
    fact = make_fact(organization="Spark Labs")

    assert check_technologies(make_line("Joined Spark Labs", fact), [fact], KNOWN) is None
    assert check_technologies(make_line("Tuned Spark jobs", fact), [fact], KNOWN) is not None
