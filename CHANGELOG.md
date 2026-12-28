# Changelog

All notable changes to this project are recorded here. The project follows semantic versioning
after its public API leaves alpha; alpha APIs may change between releases.

## Unreleased

### Added

- Validate the documented 32-character IBM Cloud account ID before issuing API requests.
- Install the built wheel and source distribution into isolated targets and import the installed
  package in CI.
- Document local workspace installation because the Cloud capability and IBM Cloud adapter are not
  available on public PyPI.
- Initial asynchronous IBM Cloud Global Search inventory adapter for Orbit Cloud.
- Pydantic configuration with secret-safe API key handling and bounded request settings.
- Fake-backed tests and package/security/operations documentation.
- Documented the supported Python 3.11–3.14 range.
