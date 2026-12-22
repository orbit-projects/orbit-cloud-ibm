# Contributing

Read the package [README](README.md), [architecture](docs/architecture/overview.md), and
[operations](docs/operations/README.md) guides before changing behavior. This repository owns only
the IBM Cloud adapter for the provider-neutral `orbit-cloud` contract. Keep normalized models and
provider-independent errors in `orbit-cloud`; do not add SDK or IBM credential behavior there.

## Development

Use Python 3.11 through 3.14 and the commands in the [development guide](docs/development/README.md).
Add focused tests with fake HTTP clients for behavior changes. Default checks must not need live
IBM credentials, Docker, or cloud services. Update user and operations documentation when
configuration, lifecycle, security, or provider behavior changes.

## Changes and pull requests

Describe the owning contract, behavior, compatibility impact, validation run, and any remaining
provider assumptions. Keep Apache-2.0 headers on maintained source files. Do not claim hosted CI,
live-provider, release, or production evidence that was not collected.
