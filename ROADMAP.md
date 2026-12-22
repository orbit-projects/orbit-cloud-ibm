# Roadmap

This roadmap describes intended work, not a release promise.

## Alpha

- Validate the read-only Global Search adapter against the current `orbit-cloud` contract.
- Complete local fake-based error, pagination, cancellation, configuration, and cleanup coverage.
- Document observed provider coverage and limitations without implying complete account inventory.

## Later

- Add opt-in live checks against a dedicated IBM Cloud test account after credentials and safe
  resource ownership are documented.
- Evaluate adapter conformance against the same contract suite used by AWS, Azure, and GCP.
- Add retry behavior only through a bounded, shared Orbit policy with safe read semantics.
