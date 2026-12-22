# ADR 0001: Use IBM Cloud Global Search v3 for read-only inventory

- **Status:** Accepted for the initial alpha implementation
- **Date:** 2026-12-23

## Context

Orbit Cloud exposes a provider-neutral read-only inventory protocol. IBM Cloud Global Search
searches resources visible to a billing account, supports typed Lucene filters, returns CRNs and
regions, and provides a continuation cursor. The provider API is eventually indexed and does not
cover every kind of IBM account data.

## Decision

Use the IBM Global Search v3 resource search operation, request only the fields needed by Orbit,
map the IBM account ID from `CloudInventoryQuery.scope`, and preserve the IBM search cursor as an
opaque page token. Use asynchronous HTTPS requests and IBM IAM's API-key grant; do not add IBM SDK
types or credentials to the provider-neutral contract.

## Consequences

The adapter is read-only and asynchronous and can use deterministic fake HTTP tests. It needs
explicit IAM and endpoint configuration, including a secret API key or `IBMCLOUD_API_KEY`. IBM's
index delay and coverage remain visible provider-specific limitations. The async IAM exchange is
owned here and must keep token lifetime, error redaction, request timeout, and cleanup behavior
covered by tests.
