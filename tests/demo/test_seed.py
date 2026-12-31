"""The seed with no database: the names it accepts and the files behind them."""

import pytest

import copilot.demo.seed
from copilot.demo.profiles import PROFILE_FILES, DemoProfile


def test_an_unknown_profile_fails_before_it_connects(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def forbid(*args: object, **kwargs: object) -> None:
        pytest.fail("the seed must not connect to the database for an unknown profile")

    monkeypatch.setattr(copilot.demo.seed, "create_database_engine", forbid)

    with pytest.raises(SystemExit) as exit_info:
        copilot.demo.seed.main(["other"])

    assert exit_info.value.code == 2
    assert "senior-backend" in capsys.readouterr().err


def test_every_profile_has_a_file() -> None:
    assert set(PROFILE_FILES) == set(DemoProfile)
    for path in PROFILE_FILES.values():
        assert path.is_file()
