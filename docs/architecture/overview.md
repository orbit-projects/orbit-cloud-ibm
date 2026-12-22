# Architecture

`orbit-cloud` owns normalized inventory models, input bounds, provider-neutral errors, and the
`CloudInventoryProvider` protocol. This package implements that protocol for IBM Cloud. It owns
IBM authentication, HTTP transport, Global Search query translation, pagination, safe error
mapping, and cleanup. It does not own a CLI, application runtime, cloud provisioning, or common
inventory models.

```text
Orbit application → orbit-cloud contract → orbit-cloud-ibm → IBM IAM + Global Search
```

`CloudInventoryQuery.scope` is mapped to IBM Global Search `account_id`; type and location filters
map to `type` and `region` Lucene clauses. The adapter requests only `crn`, `name`, `type`, and
`region`, maps CRN to `CloudResource.resource_id`, and passes the provider search cursor through as
an opaque Orbit page token. It does not claim that Global Search covers every resource or that
indexed records are current.

The adapter uses an async HTTP client so caller cancellation propagates through outbound requests.
One owned client is created lazily, requests are concurrency-bounded, timeouts are finite, IAM
bearer tokens are reused only until near expiry, and `aclose()` waits for in-flight operations
before closing transport resources. API key and token values are never placed in Orbit models or
normalized errors.

## Provider mapping

| Orbit field | IBM Global Search | Notes |
| --- | --- | --- |
| `scope` | `account_id` | One IBM Cloud billing account ID |
| `resource_types` | Lucene `type` clause | Exact quoted values joined with `OR` |
| `locations` | Lucene `region` clause | Exact quoted values joined with `OR` |
| `resource_id` | `crn` | Provider-native CRN, potentially sensitive |
| `name` | `name` | Omitted if IBM does not return it |
| `location` | `region` | Omitted if IBM does not return it |
| `page_token` | `search_cursor` | Opaque and bound to the same query |

## Decisions

The adapter uses IBM's [Global Search v3
operation](https://cloud.ibm.com/docs/apis/search?code=python#find-instances-of-resources-v3) and a
native async HTTP transport.
Provider-neutral contracts remain in `orbit-cloud`. See [ADR 0001](adr/0001-global-search-v3.md).
