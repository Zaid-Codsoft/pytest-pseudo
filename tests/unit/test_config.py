from __future__ import annotations

from pathlib import Path

import pytest

from pytest_pseudo.config import (
    DEFAULT_EXCLUDE,
    ConfigError,
    Settings,
    apply_file_config,
    auto_jobs,
    default_paths,
    load_file_config,
    parse_fail_on,
    parse_jobs,
    parse_timeout,
)


def test_missing_pyproject_gives_empty_config(tmp_path: Path) -> None:
    assert load_file_config(tmp_path) == {}


def test_reads_tool_table(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.pytest-pseudo]\nbase = "develop"\npaths = ["lib"]\nworkers = 3\n', encoding="utf-8"
    )
    section = load_file_config(tmp_path)
    settings = Settings(root=tmp_path)
    apply_file_config(settings, section)
    assert settings.base == "develop"
    assert settings.base_explicit is True
    assert settings.paths == ["lib"]
    assert settings.jobs == 3


def test_all_keys_apply(tmp_path: Path) -> None:
    settings = Settings(root=tmp_path)
    apply_file_config(
        settings,
        {
            "exclude": ["a/**"],
            "extend-exclude": "b/**",
            "timeout": 7,
            "fail-on": "any",
            "baseline": "base.json",
            "pytest-args": ["tests", "-q"],
        },
    )
    assert settings.exclude == ["a/**", "b/**"]
    assert settings.timeout == 7.0
    assert settings.fail_on == "any"
    assert settings.baseline == Path("base.json")
    assert settings.pytest_args == ["tests", "-q"]


def test_unknown_key_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[tool.pytest-pseudo]\nbogus = 1\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="unknown key"):
        load_file_config(tmp_path)


def test_broken_toml_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[tool\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="cannot parse"):
        load_file_config(tmp_path)


def test_non_table_section_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[tool]\npytest-pseudo = "x"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="must be a table"):
        load_file_config(tmp_path)


@pytest.mark.parametrize(
    ("section", "message"),
    [
        ({"base": ""}, "base"),
        ({"paths": 3}, "paths"),
        ({"paths": ["ok", 1]}, "paths"),
        ({"baseline": 5}, "baseline"),
    ],
)
def test_bad_values(tmp_path: Path, section: dict[str, object], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        apply_file_config(Settings(root=tmp_path), section)


def test_parse_jobs() -> None:
    assert parse_jobs("auto") == auto_jobs()
    assert parse_jobs(None) == auto_jobs()
    assert parse_jobs("4") == 4
    with pytest.raises(ConfigError):
        parse_jobs("0")
    with pytest.raises(ConfigError):
        parse_jobs("many")


def test_parse_timeout() -> None:
    assert parse_timeout("2.5") == 2.5
    assert parse_timeout(3) == 3.0
    for bad in (0, -1, "x", True, None):
        with pytest.raises(ConfigError):
            parse_timeout(bad)


def test_parse_fail_on() -> None:
    assert parse_fail_on("never") == "never"
    with pytest.raises(ConfigError):
        parse_fail_on("sometimes")


def test_default_paths(tmp_path: Path) -> None:
    assert default_paths(tmp_path) == ["."]
    (tmp_path / "src").mkdir()
    assert default_paths(tmp_path) == ["src"]


@pytest.mark.parametrize(
    ("relpath", "excluded"),
    [
        ("tests/test_a.py", True),
        ("pkg/tests/helpers.py", True),
        ("test_top.py", True),
        ("pkg/thing_test.py", True),
        ("conftest.py", True),
        (".venv/lib/x.py", True),
        ("docs/conf.py", True),
        ("setup.py", True),
        ("src/pkg/core.py", False),
        ("src/pkg/testimony.py", False),
    ],
)
def test_default_excludes(tmp_path: Path, relpath: str, excluded: bool) -> None:
    assert Settings(root=tmp_path, exclude=list(DEFAULT_EXCLUDE)).is_excluded(relpath) is excluded


def test_auto_jobs_follows_cpu_count(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("os.cpu_count", lambda: 6)
    assert auto_jobs() == 6
    monkeypatch.setattr("os.cpu_count", lambda: None)
    assert auto_jobs() == 1
