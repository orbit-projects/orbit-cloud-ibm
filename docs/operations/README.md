# Operations

Create an IBM Cloud service ID with only the Global Search `global-search-tagging.resource.read`
action for the intended account/resources. Deliver its API key through a secret manager or the
`IBMCLOUD_API_KEY` environment variable. Prefer workload-managed injection and rotate credentials
according to the account's policy. The adapter does not create accounts, service IDs, policies, or
resources.

The default public endpoints are IBM IAM and the global Global Search endpoint. Custom service and
IAM endpoints must use HTTPS. The adapter verifies TLS certificates, does not follow redirects,
limits concurrent requests, and applies finite request timeouts. Configure `max_concurrency` and
`request_timeout_seconds` for the application capacity and service latency budget.

Call `await provider.aclose()` during application shutdown. Shutdown blocks new work and waits for
active requests before closing the HTTP transport. A failed close is reported to the caller. IAM
or service failures produce sanitized `CloudOperationError` values; retryable codes may be retried
by the application's shared resilience policy. Do not retry permission or configuration errors.

Global Search may omit resources that are not supported, not yet indexed, or not visible to the
configured identity. Monitor returned errors and `CloudInventoryPage.partial` when supplied by the
provider. Validate account coverage against IBM Cloud's service documentation before using an
inventory for compliance or deletion decisions.
