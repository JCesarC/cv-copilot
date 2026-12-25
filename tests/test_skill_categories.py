import pytest

from copilot.domain import SkillCategory, Technology
from copilot.skill_categories import category_lookup


@pytest.mark.parametrize(
    ("name", "category"),
    [("python", SkillCategory.LANGUAGES), ("Next.js", SkillCategory.FRONTEND), ("Foo", None)],
)
def test_common_technologies_have_a_usual_group(name: str, category: SkillCategory | None) -> None:
    assert category_lookup()(name) is category


def test_any_name_of_a_technology_finds_its_group() -> None:
    category_of = category_lookup([Technology(name="Elastic", aliases=("Elasticsearch", "ES"))])

    assert category_of("es") is SkillCategory.DATABASES


def test_the_group_that_the_maintainer_chose_wins() -> None:
    technology = Technology(name="PostgreSQL", aliases=("Postgres",), category=SkillCategory.AI)

    category_of = category_lookup([technology])

    assert (category_of("PostgreSQL"), category_of("postgres")) == (SkillCategory.AI,) * 2
