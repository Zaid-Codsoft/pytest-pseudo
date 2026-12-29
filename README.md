# pytest-pseudo

[![PyPI](https://img.shields.io/pypi/v/pytest-pseudo.svg)](https://pypi.org/project/pytest-pseudo/)
[![Python](https://img.shields.io/pypi/pyversions/pytest-pseudo.svg)](https://pypi.org/project/pytest-pseudo/)
[![CI](https://github.com/Zaid-Codsoft/pytest-pseudo/actions/workflows/ci.yml/badge.svg)](https://github.com/Zaid-Codsoft/pytest-pseudo/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Find the functions your tests run but would never notice breaking.**

Coverage tells you a line ran. pytest-pseudo tells you whether any test would notice if it broke.

For each function you changed, pytest-pseudo swaps the whole body for a trivial one
(`return None`, `return 0`, `return False`, `pass`, ...) and re-runs only the tests that
cover it. If every test still passes, that function is **pseudo-tested**: the tests run
it, but none of them checks what it does.

```text
$ pytest-pseudo --diff
pytest-pseudo  12 function(s), 41 test(s), 19 mutant run(s), 9.8s

  PSEUDO    src/billing/discount.py:14  tests still pass when apply_discount returns 0.0 or returns 1.0
  PARTIAL   src/auth/flags.py:31        tests catch is_admin when it returns False, but not when it returns True
  OK        10 function(s) tested

2 new finding(s).
  fix apply_discount: Add an assertion on the exact result or side effect of apply_discount in one of: tests/test_discount.py::test_type
  fix is_admin: Add a test case where the expected behaviour differs from: it returns True
```

## Why

AI coding agents now write a large share of tests, and many of those tests execute code
without checking its result: `assert isinstance(total, float)`, `assert result is not None`,
or no assertion at all. Line coverage reports 90% and broken logic still ships.

Full mutation testing (mutmut, cosmic-ray) catches this, but it makes dozens of tiny
changes per line and can take hours, so few teams run it on every commit.

pytest-pseudo uses **extreme mutation**: one to three whole-body replacements per
function, and only for the functions in your diff. That is usually seconds to a couple
of minutes, so it can run on every pull request. The method comes from
[Descartes](https://github.com/STAMP-project/pitest-descartes) for Java, where it found
pseudo-tested methods in well-known, well-covered projects.

It found two in more-itertools 10.5.0: the tests for `dft` and `idft` pass even when
both functions yield nothing, because `all(map(cmath.isclose, result, expected))` is
`True` for an empty result.

## Install

```bash
pip install pytest-pseudo
```

Python 3.10 to 3.14 on Linux, macOS and Windows. It needs `pytest>=8.2`, `coverage` and
`libcst`, and nothing else.

## Use

```bash
pytest-pseudo --diff                 # functions changed since origin/main (or main)
pytest-pseudo --diff release-1.4     # changed since another branch or tag
pytest-pseudo src/billing            # every function in a folder
pytest --pseudo --pseudo-diff        # the same, from pytest itself
```

`--diff` compares the working tree with the merge-base, so staged, unstaged and
untracked files all count: you can check your work before you commit.

Run it from the project root, with the project importable the way your tests import it
(an editable install, or `pythonpath = ["src"]` in your pytest config).

### What the verdicts mean

| Verdict | Meaning | Counts as a finding |
| --- | --- | --- |
| `PSEUDO` | Every covering test still passes for every replacement body | yes |
| `PARTIAL` | Some replacements are caught, others are not (for example `True` caught, `False` missed) | yes |
| `OK` | A test fails for every replacement | no |
| `UNCOVERED` | No passing test runs the function | no |
| `SKIPPED` | Excluded, already trivial, or nothing meaningful to replace | no |
| `ERROR` | The function could not be checked; the reason is shown | no |

### Replacement bodies

The replacement depends on the return annotation:

| Annotation | Replacements |
| --- | --- |
| none, and the function returns a value | `return None` |
| none, and it returns nothing / `-> None` | `pass` |
| `bool` | `return True`, `return False` |
| `int` / `float` | `return 0`, `return 1` / `return 0.0`, `return 1.0` |
| `str` / `bytes` | `return ""`, `return "A"` / `return b""`, `return b"A"` |
| `list`, `Sequence`, `Iterable` | `return []` |
| `dict`, `Mapping` | `return {}` |
| `set`, `frozenset`, `tuple` | `return set()`, `return frozenset()`, `return ()` |
| `Optional[X]`, `X \| None`, `Union[...]` | `return None` plus the replacements for each member |
| anything else | `return None` |
| generators | `return; yield` (yields nothing) |

A replacement identical to the original body is dropped. Docstrings are kept.

### Skipping functions

```python
def debug_dump(state):  # pseudo: skip
    ...

from pytest_pseudo import pseudo_skip

@pseudo_skip
def log_event(event): ...
```

Abstract methods, `@overload` stubs, Protocol methods, `__repr__`/`__str__`/`__format__`/`__del__`,
and bodies that already do nothing (`pass`, `...`, `return None`, `raise NotImplementedError`)
are skipped automatically. Nested functions are covered by their outer function.

## Configuration

All options can live in `pyproject.toml`; command-line options win.

```toml
[tool.pytest-pseudo]
base = "origin/main"            # ref for --diff
paths = ["src"]                 # where to look for functions (default: src/ or .)
extend-exclude = ["src/legacy/**", "**/*_pb2.py"]
timeout = 30                    # seconds per mutant run (default: from test durations)
workers = "auto"                # parallel mutant runs
fail-on = "new"                 # "new" | "any" | "never"
baseline = ".pseudo-baseline.json"
pytest-args = ["tests", "-q"]   # passed to every pytest run
```

Test files (`tests/`, `test_*.py`, `*_test.py`, `conftest.py`), virtual environments,
`build/`, `dist/` and `docs/` are excluded by default; `exclude` replaces that list and
`extend-exclude` adds to it.

### Command line

```text
pytest-pseudo [PATHS ...] [--diff [BASE]] [-j N] [--timeout S] [--fail-on new|any|never]
              [--baseline FILE] [--baseline-write] [--json FILE] [--sarif FILE]
              [--pytest-args "ARGS"] [--no-cache] [-v] [-q] [--color | --no-color]
```

From pytest: `--pseudo`, `--pseudo-diff`, `--pseudo-base REF`, `--pseudo-jobs`,
`--pseudo-json`, `--pseudo-sarif`, `--pseudo-baseline`, `--pseudo-baseline-write`,
`--pseudo-fail-on`, `--pseudo-timeout`, `--pseudo-no-cache`. Other arguments (test paths,
`-k`, `-o`, ...) go to the inner pytest runs.

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | No new findings (or `--fail-on never`) |
| 1 | New findings (`--fail-on any`: any findings) |
| 2 | Usage or configuration error, or the test suite could not run |
| 3 | Internal error |

## Adopting it on an existing codebase

Record today's findings once, then fail only on new ones:

```bash
pytest-pseudo --baseline-write     # writes .pseudo-baseline.json; commit it
pytest-pseudo                      # exits 1 only for findings not in the baseline
```

Findings are fingerprinted by file, function name and normalised body, so the baseline
survives line moves and reformatting, and a finding comes back if the function changes.

## CI

### GitHub Action

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0                 # --diff needs the base branch
- uses: actions/setup-python@v5
  with:
    python-version: "3.13"
- run: pip install -e . -r requirements-dev.txt   # your project and its test deps
- uses: Zaid-Codsoft/pytest-pseudo@v1
  with:
    base: origin/${{ github.base_ref || 'main' }}
```

The action writes `pytest-pseudo.sarif`; upload it to see findings inline on the pull
request:

```yaml
- uses: github/codeql-action/upload-sarif@v3
  if: always()
  with:
    sarif_file: pytest-pseudo.sarif
```

### pre-commit

```yaml
- repo: https://github.com/Zaid-Codsoft/pytest-pseudo
  rev: v1.0.0
  hooks:
    - id: pytest-pseudo
```

The hook uses your current environment (`language: system`), because it has to run your
tests.

### Reports

- `--json FILE`: one object per function with verdict, tests, each replacement and its
  result, fingerprint and a fix hint. Stable schema (`"schema": 1`).
- `--sarif FILE`: SARIF 2.1.0 with rules `PSEUDO001` (pseudo-tested) and `PSEUDO002`
  (partially tested), and `baselineState` for each result.

## For AI coding agents

Add this to your `AGENTS.md`, `CLAUDE.md` or rules file:

```markdown
After writing or changing tests, run `pytest-pseudo --diff --json pseudo.json`.
For every function with verdict "pseudo" or "partial", strengthen the tests named in
"tests" until the function's verdict is "tested". Use the "hint" field. Do not weaken
or delete existing assertions, and do not add `# pseudo: skip` to silence a finding.
```

## How it works

1. **Targets**: changed line ranges from `git diff -U0` are mapped to functions and
   methods with libcst.
2. **Coverage map**: the suite runs once with a coverage context per test, which records
   which tests execute which lines. Tests that already fail are left out. The map is
   cached in `.pytest-pseudo-cache/` until a Python or test config file changes.
3. **Replacements**: each function gets one to three trivial bodies chosen from its
   return annotation.
4. **Runs**: for each replacement, a fresh pytest process runs only the covering tests.
   An import hook serves the mutated source from memory, so **files on disk are never
   changed** and a crash cannot leave your repository dirty. Runs go in parallel, each
   with a timeout. A timeout or a crash counts as detected.
5. **Verdicts and reports** as above.

### Limits

- Only pure-Python functions are mutated; C extensions and code generated at runtime are not.
- The tests must import the module from your working copy. If they import an installed,
  non-editable copy, the function is reported as `ERROR` with that reason.
- Tests that start subprocesses running your code are not seen by the mutation in those
  subprocesses.
- pytest-cov and pytest-xdist are turned off inside pytest-pseudo's own runs.

## Compared with

| Tool | Approach | Difference |
| --- | --- | --- |
| [mutmut](https://github.com/boxed/mutmut), [cosmic-ray](https://github.com/sixty-north/cosmic-ray) | Fine-grained mutation testing | Many mutants per line; thorough but slow. pytest-pseudo is the fast daily check, these are the deep periodic one. |
| [vacuous](https://pypi.org/project/vacuous/), [falsegreen](https://pypi.org/project/falsegreen/) | Static analysis of test code | Never run the tests, so they can't tell whether a function is really checked. |
| [pitest-descartes](https://github.com/STAMP-project/pitest-descartes) | Extreme mutation for Java | The same idea, for the JVM. |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md).
Bug reports with a small project that reproduces the problem are the most useful thing
you can send. Security issues go through [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
