import pytest

from copilot.domain import Role
from copilot.pipeline.roles import role_from_title


@pytest.mark.parametrize(
    ("title", "role"),
    [
        ("Senior Backend Engineer", Role.BACKEND),
        ("Back-end Developer", Role.BACKEND),
        ("Desarrollador Back End", Role.BACKEND),
        ("Backend Engineer, AI Platform", Role.BACKEND),
        ("Staff Full Stack Engineer", Role.FULL_STACK),
        ("Fullstack Developer (AWS)", Role.FULL_STACK),
        ("AI Engineer", Role.AI),
        ("Ingeniero de IA", Role.AI),
        ("Machine Learning Platform Engineer", Role.AI),
        ("Platform Engineer (Kubernetes)", Role.CLOUD),
        ("Site Reliability Engineer", Role.CLOUD),
        ("Ingeniera de infraestructura", Role.CLOUD),
        ("Software Engineer", Role.SOFTWARE),
        ("Software Engineer, Maintainability", Role.SOFTWARE),
        ("Ingeniero/a de datos", Role.SOFTWARE),
        (None, Role.SOFTWARE),
    ],
)
def test_the_title_names_the_role(title: str | None, role: Role) -> None:
    assert role_from_title(title) is role
