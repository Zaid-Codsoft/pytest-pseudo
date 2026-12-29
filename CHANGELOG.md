# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/).

## [1.0.0] - 2026-12-29

First release.

### Added

- Extreme mutation testing for pytest: each function's body is replaced with one to
  three trivial bodies chosen from its return annotation, and only the tests that cover
  it are re-run.
- Verdicts per function: tested, pseudo, partial, not covered, skipped, error.
- `--diff [BASE]`: check only functions changed since the merge-base, including staged,
  unstaged and untracked files.
- `pytest --pseudo` plugin entry point and the `pytest-pseudo` command.
- Per-test coverage map with a cache in `.pytest-pseudo-cache/`.
- Mutated code is served from memory by an import hook; files on disk are never changed.
- Parallel runs (`-j`), per-run timeouts derived from test durations, crash handling.
- Baseline file (`--baseline-write`) so CI fails only on new findings.
- Terminal, JSON and SARIF 2.1.0 reports; exit codes 0/1/2/3.
- `# pseudo: skip` comment and `@pseudo_skip` decorator; automatic skips for abstract,
  overload, Protocol, trivial and repr-like methods.
- `[tool.pytest-pseudo]` configuration in `pyproject.toml`.
- GitHub Action and pre-commit hook.

[1.0.0]: https://github.com/Zaid-Codsoft/pytest-pseudo/releases/tag/v1.0.0
