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

## Release readiness

Before publishing a release, verify the candidate revision and built artifacts:

- Require hosted Python 3.11–3.14 quality jobs, dependency audit, coverage floor, wheel/source
  builds, and package inspection on the release commit. CI also installs each archive into a
  separate temporary target without resolving dependencies and verifies imports from both. Confirm
  the built files contain the typed marker and public modules while excluding credentials, fixtures,
  and local files.
- Check supported `httpx` and Pydantic versions against IAM token exchange, Global Search request
  and response handling, and async client shutdown. Align dependency bounds with compatibility
  evidence.
- Preserve fake HTTP coverage for API-key injection and redaction, token reuse/expiry, billing
  account scope, type/region filters, cursor handling, response bounds, sanitized errors, and
  cancellation/cleanup behavior. These tests do not prove IBM service availability or account-wide
  coverage.
- Verify the `global-search-tagging.resource.read` permission and least-privilege service ID.
  Document index freshness and incomplete inventory coverage. The adapter does not auto-retry;
  applications should compose Orbit's shared retry policy with idempotent reads.
- Check that only the documented CRN/name/type/region fields leave the adapter. Keep API keys,
  bearer tokens, CRNs, cursors, tags, and raw provider documents out of logs and CI artifacts.
- Confirm changelog, supported Python range, alpha status, and package metadata match the release.
  Optional live checks must use a dedicated non-production account and synthetic resources.
