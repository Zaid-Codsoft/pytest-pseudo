# Security policy

## Supported versions

The latest release on PyPI gets security fixes.

## What pytest-pseudo runs

pytest-pseudo runs your own test suite on your own machine, with modified copies of your
own functions held in memory. It makes no network requests and sends no telemetry. It
never writes to your source files; it writes only the reports you ask for, the baseline
file, and its cache folder `.pytest-pseudo-cache/`.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private vulnerability reporting:
<https://github.com/Zaid-Codsoft/pytest-pseudo/security/advisories/new>.
You will get a reply within 7 days.
