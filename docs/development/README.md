# Development

The package supports Python 3.11 through 3.14. Use a virtual environment and install the editable
development dependencies:

```bash
python -m pip install -e '.[dev]' build
pytest --cov=orbit_cloud_ibm --cov-report=term-missing --cov-fail-under=90
ruff check src tests
ruff format --check src tests
mypy
python -m build
```

Tests use fake async HTTP boundaries and must not need IBM credentials or live services. Live checks
are opt-in, require a dedicated non-production account and least-privilege service ID, and must not
log API keys, tokens, resource identifiers, or raw provider payloads. A fake transport validates
mapping behavior; it is not evidence of current IBM service availability or account coverage.

Run dependency audit and hosted CI gates before a release candidate. Report exact Python versions,
package artifacts, and any optional live services actually exercised.
