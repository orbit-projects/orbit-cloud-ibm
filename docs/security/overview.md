# Security

## Assets and trust boundaries

The adapter handles an IBM API key, IAM bearer token, account ID, resource CRNs, and provider
inventory metadata. The application supplies configuration and query values; IBM IAM and Global
Search are remote trust boundaries. This package performs read-only Global Search calls.

## Controls

- Keep API keys in a secret manager or workload environment; Pydantic `SecretStr` masks configured
  keys from repr output.
- Use HTTPS with certificate verification. Custom endpoint URLs must be HTTPS and cannot embed
  credentials, query strings, or fragments.
- Request only `crn`, `name`, `type`, and `region`; raw provider responses are not returned.
- Normalize provider failures without including response bodies, credentials, or tokens.
- Bound concurrency and request time. Propagate task cancellation and close transports on shutdown.
- Grant only `global-search-tagging.resource.read` for the narrowest applicable resource scope.

## Limitations

Resource IDs and names can be sensitive even when credentials are removed. Applications must apply
their own data retention and log access policy. Python cannot guarantee in-memory secret
zeroization. The package does not validate IBM account policy, provider indexing completeness,
network egress controls, or deployment secret distribution.
