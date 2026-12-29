from __future__ import annotations

import sys
from pathlib import Path

import pytest

from pytest_pseudo import cli, plugin
from pytest_pseudo.coverage_map import CoverageMap, project_fingerprint
from pytest_pseudo.importhook import install, same_file
from pytest_pseudo.runner import isolation_args, mutant_passthrough
from pytest_pseudo.targets import find_targets


def _settings(tmp_path: Path, *argv: str):
    return cli.settings_from_args(cli.build_parser().parse_args(list(argv)), tmp_path)


def test_cli_defaults(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    assert s.paths == ["."]
    assert s.diff is False
    assert s.fail_on == "new"
    assert s.use_cache is True


def test_cli_overrides_file_config(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.pytest-pseudo]\nbase = "dev"\npaths = ["lib"]\nfail-on = "any"\n', encoding="utf-8"
    )
    s = _settings(
        tmp_path,
        "src",
        "--diff",
        "-j",
        "2",
        "--timeout",
        "9",
        "--fail-on",
        "never",
        "--baseline",
        "b.json",
        "--json",
        "r.json",
        "--sarif",
        "r.sarif",
        "--pytest-args",
        "tests -k 'a or b'",
        "--no-cache",
        "-v",
        "--no-color",
    )
    assert s.paths == ["src"]
    assert s.diff is True
    assert s.base == "dev"
    assert s.jobs == 2
    assert s.timeout == 9.0
    assert s.fail_on == "never"
    assert s.baseline == Path("b.json")
    assert s.json_out == Path("r.json")
    assert s.sarif_out == Path("r.sarif")
    assert s.pytest_args == ["tests", "-k", "a or b"]
    assert s.use_cache is False
    assert s.verbose is True
    assert s.color is False


def test_cli_explicit_diff_base(tmp_path: Path) -> None:
    s = _settings(tmp_path, "--diff", "release")
    assert s.base == "release"
    assert s.base_explicit is True


def test_main_reports_config_errors(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text("[tool.pytest-pseudo]\nnope = 1\n", encoding="utf-8")
    assert cli.main([]) == 2
    assert "unknown key" in capsys.readouterr().err


def test_main_with_nothing_to_check(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--json", "r.json"]) == 0
    assert "no functions to check" in capsys.readouterr().out
    assert (tmp_path / "r.json").is_file()


def test_main_internal_error(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)

    def boom(settings):
        raise RuntimeError("bug")

    monkeypatch.setattr(cli, "run", boom)
    assert cli.main([]) == 3
    assert "internal error" in capsys.readouterr().err


def test_strip_pseudo_args() -> None:
    args = ["--pseudo", "--pseudo-diff", "--pseudo-base", "main", "--pseudo-json=r.json", "tests", "-k", "x"]
    assert plugin.strip_pseudo_args(args) == ["tests", "-k", "x"]


def test_mutant_passthrough() -> None:
    args = ["tests", "-k", "slow", "-mfast", "-o", "x=1", "--import-mode=importlib", "-p", "no:foo", "-x"]
    assert mutant_passthrough(args) == ["-o", "x=1", "--import-mode=importlib", "-p", "no:foo", "-x"]


def test_isolation_args() -> None:
    args = isolation_args()
    assert args[:4] == ["-p", "no:cacheprovider", "-p", "no:randomly"]


def test_coverage_map_selects_passing_tests() -> None:
    target = find_targets(Path("m.py").resolve(), "m.py", None, source="def f():\n    x = 1\n    return x\n")[
        0
    ]
    key = str(Path("m.py").resolve())
    cmap = CoverageMap(
        lines={key: {1: {""}, 2: {"t::a", "t::bad"}, 3: {"t::b", "t::skip"}}},
        outcomes={"t::a": "passed", "t::b": "passed", "t::bad": "failed", "t::skip": "skipped"},
        durations={"t::a": 0.1},
    )
    assert cmap.tests_for(target) == ["t::a", "t::b"]
    assert cmap.failing_tests() == ["t::bad"]
    again = CoverageMap.from_json(cmap.to_json())
    assert again.tests_for(target) == ["t::a", "t::b"]
    assert again.from_cache is True


def test_project_fingerprint_changes_with_content(tmp_path: Path) -> None:
    f = tmp_path / "a.py"
    f.write_text("x = 1\n", encoding="utf-8")
    first = project_fingerprint(tmp_path, [f], ["tests"])
    assert first == project_fingerprint(tmp_path, [f], ["tests"])
    assert first != project_fingerprint(tmp_path, [f], ["other"])
    f.write_text("x = 2\n", encoding="utf-8")
    assert first != project_fingerprint(tmp_path, [f], ["tests"])


def test_import_hook_serves_mutated_source(tmp_path: Path) -> None:
    module_file = tmp_path / "hooked_mod.py"
    module_file.write_text("VALUE = 1\n", encoding="utf-8")
    loaded: list[bool] = []
    finder = install(str(module_file), "VALUE = 99\n", lambda: loaded.append(True))
    sys.path.insert(0, str(tmp_path))
    try:
        import hooked_mod  # type: ignore[import-not-found]

        assert hooked_mod.VALUE == 99
        assert loaded == [True]
        assert module_file.read_text(encoding="utf-8") == "VALUE = 1\n"
        assert finder.find_spec("json", None) is None
    finally:
        sys.meta_path.remove(finder)
        sys.path.remove(str(tmp_path))
        sys.modules.pop("hooked_mod", None)


def test_same_file(tmp_path: Path) -> None:
    f = tmp_path / "x.py"
    f.write_text("", encoding="utf-8")
    assert same_file(str(f), str(tmp_path / "." / "x.py"))
    assert not same_file(str(f), str(tmp_path / "y.py"))


@pytest.mark.parametrize("argv", [["--fail-on", "maybe"], ["--color", "--no-color"]])
def test_bad_cli_values(argv) -> None:
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(argv)
