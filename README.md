# Orbit Cloud IBM

`orbit-cloud-ibm` implements Orbit Cloud's read-only `CloudInventoryProvider` contract using IBM
Cloud Global Search. It searches resources visible to one billing account and returns bounded,
provider-neutral metadata. It does not provision, update, tag, or delete resources.

**Status:** unpublished alpha. The default tests use fake HTTP responses and require no IBM Cloud
account or credentials. No live-provider, hosted CI, production support, or release-readiness claim
is made.
The package supports Python 3.11 through 3.14; review the [changelog](CHANGELOG.md) when upgrading.

## Install

From the Orbit workspace root, install the capability and IBM Cloud adapter:

```bash
python -m pip install -e ./orbit-cloud -e ./orbit-cloud-ibm
```

## Use

```python
from orbit_cloud import CloudInventoryQuery
from orbit_cloud_ibm import IBMCloudInventory

inventory = IBMCloudInventory()
try:
    page = await inventory.list_resources(
        CloudInventoryQuery(
            scope="your-ibm-cloud-account-id",
            resource_types=("service_instance",),
            locations=("us-south",),
            page_size=100,
        )
    )
    for resource in page.resources:
        print(resource.resource_type, resource.location)
finally:
    await inventory.aclose()
```

The adapter reads `IBMCLOUD_API_KEY` when the first request runs. An explicit Pydantic
`IBMCloudInventoryConfig(api_key=SecretStr(...))` can be supplied when the application owns
credential delivery. Do not put API keys in source control, command arguments, or logs. The
identity needs the IBM Cloud Global Search `global-search-tagging.resource.read` action for the
resources it should see. See IBM's [Global Search API and IAM
reference](https://cloud.ibm.com/docs/apis/search?code=python) for current API behavior and IAM
actions.

`scope` is the IBM Cloud billing account ID. `resource_types` map to IBM's `type` field and
`locations` map to `region`. Returned resource IDs are IBM Cloud Resource Names (CRNs); a page
cursor is opaque and must be reused only with the same account and filters. Global Search returns
resources visible to the caller and its coverage/index freshness varies by service. This is not a
complete inventory guarantee. The API does not expose all IBM account data, including IAM API keys,
users, billing data, and deployable architecture records.
The account ID must be its 32-character identifier, as shown in IBM Cloud account settings.

The adapter uses asynchronous HTTPS requests, finite request timeouts, bounded concurrency, IAM
token reuse, sanitized errors, cancellation propagation, and explicit asynchronous cleanup. It
does not retry automatically; retryable status is exposed through Orbit's normalized error so the
application can apply its shared retry policy. Only the requested `crn`, `name`, `type`, and
`region` fields are returned; raw provider documents, tags, and IAM data are not copied into Orbit
models.

## Documentation and development

Read the [architecture](docs/architecture/overview.md), [operations](docs/operations/README.md),
[security](docs/security/overview.md), and [development](docs/development/README.md) guides.

```bash
python -m pip install -e '.[dev]' build
pytest --cov=orbit_cloud_ibm --cov-report=term-missing --cov-fail-under=90
ruff check src tests
ruff format --check src tests
mypy
python -m build
```

Live validation is opt-in, must use a dedicated non-production IBM Cloud account and synthetic
resource scope, and must never record API keys, tokens, CRNs, or raw provider responses.

Licensed under Apache-2.0.
