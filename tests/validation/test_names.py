import pytest

from copilot.validation.names import blank, find_names


@pytest.mark.parametrize(
    ("text", "names", "expected"),
    [
        ("Moved to kubernetes", {"Kubernetes"}, ["kubernetes"]),
        ("Ready to go, written in Go", {"Go"}, ["Go"]),
        ("Built with React Native", {"React", "React Native"}, ["React Native"]),
        ("C++ and C# services", {"C"}, []),
        ("Node.js services", {"Node"}, []),
        ("Uses JavaScript", {"Java"}, []),
        ("R&D team", {"R"}, []),
        ("Runs on C++.", {"C++"}, ["C++"]),
        ("Built on .NET", {".NET"}, [".NET"]),
        ("Nothing here", set(), []),
    ],
)
def test_find_names_matches_whole_names(text: str, names: set[str], expected: list[str]) -> None:
    assert [text[start:end] for start, end in find_names(text, names)] == expected


def test_blank_keeps_positions() -> None:
    assert blank("Uses HTTP/2 now", [(5, 11)]) == "Uses        now"
