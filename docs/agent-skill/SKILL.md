---
name: pytest-pseudo
description: After writing or changing Python tests, check that they actually test the changed functions with pytest-pseudo, and strengthen any test that would not notice the function breaking.
---

# Check that new tests really test the code

Use this after you write or change tests in a Python project that uses pytest.

1. Run `pytest-pseudo --diff --json pseudo.json` from the project root.
   Install it first if needed: `pip install pytest-pseudo`.
2. Read `pseudo.json`. Each entry in `functions` has a `verdict`.
3. For every function whose verdict is `pseudo` or `partial`:
   - Open the tests listed in its `tests` field.
   - Follow its `hint`: assert on the exact return value or side effect, or add a case
     where the expected result differs from the replacement in `mutants` that `survived`.
4. Run `pytest-pseudo --diff` again. Repeat until no `pseudo` or `partial` verdicts remain.

Rules:

- Never weaken, delete or skip an existing assertion to make the report clean.
- Never add `# pseudo: skip` or `@pseudo_skip` to hide a finding unless the user asks.
- A verdict of `not_covered` means no test runs the function; write one if the task
  calls for tests of that function.
- A verdict of `error` explains why in `reason`, often that the tests import an installed
  copy of the package; an editable install (`pip install -e .`) fixes that.
