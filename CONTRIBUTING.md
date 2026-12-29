# Contributing

Thanks for helping. Bug reports, fixes and new golden fixtures are all welcome.

## Set up

```bash
git clone https://github.com/Zaid-Codsoft/pytest-pseudo
cd pytest-pseudo
uv sync            # or: python -m venv .venv && pip install -e . --group dev
```

## Checks

Every pull request must pass these, the same as CI:

```bash
ruff check src tests
ruff format --check src tests
mypy
pytest -n auto                 # unit, property and golden tests
python benchmarks/bench.py     # must stay under 60 s on 4 cores
pytest-pseudo                  # dogfood: no pseudo-tested functions in src/
```

## Tests

- `tests/unit/`: one file per module, no subprocesses.
- `tests/property/`: Hypothesis checks that every planned replacement compiles and
  keeps the function signature.
- `tests/golden/fixtures/<name>/`: small projects with an `expected.json` that lists the
  verdict for each function. `tests/golden/test_golden.py` runs each one and also checks
  that no file was modified.

Every bug fix starts with a golden fixture (or unit test) that fails before the fix.

## Pull requests

- Keep each pull request to one change, with a test.
- Add a line to `CHANGELOG.md` under an `Unreleased` heading.
- Rule names, JSON fields and fingerprints are part of the public interface; changing
  them needs a major version.
