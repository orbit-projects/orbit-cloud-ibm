"""Contract tests for IBM Cloud inventory mapping and lifecycle."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
from orbit_cloud import CloudConfigurationError, CloudInventoryQuery, CloudOperationError
from pydantic import SecretStr

from orbit_cloud_ibm import IBMCloudInventory, IBMCloudInventoryConfig

ACCOUNT_ID = "0123456789abcdef0123456789abcdef"


class FakeResponse:
    """Small response value matching the HTTPX fields used by the adapter."""

    def __init__(self, status_code: int, payload: Any) -> None:
        self.status_code = status_code
        self._payload = payload
        self.headers: dict[str, str] = {}

    def json(self) -> Any:
        return self._payload


class FakeClient:
    """Deterministic IAM and Global Search HTTP boundary."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.search_response = FakeResponse(
            200,
            {
                "items": [
                    {
                        "crn": "crn:v1:bluemix:public:cos:global:a/acct:instance::",
                        "name": "reports",
                        "type": "service_instance",
                        "region": "us-south",
                    }
                ],
                "search_cursor": "opaque-cursor",
            },
        )
        self.iam_response = FakeResponse(
            200, {"access_token": "sensitive-token", "expires_in": 3600}
        )
        self.closed = False

    async def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append((url, kwargs))
        if url.endswith("/identity/token"):
            return self.iam_response
        return self.search_response

    async def aclose(self) -> None:
        self.closed = True


async def test_maps_account_query_and_resource_page_without_exposing_cursor_or_token() -> None:
    client = FakeClient()
    config = IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key"))
    provider = IBMCloudInventory(config, client_factory=lambda: client)

    page = await provider.list_resources(
        CloudInventoryQuery(
            scope=ACCOUNT_ID,
            resource_types=("service_instance", "bucket"),
            locations=("us-south", "eu-de"),
            page_size=40,
        )
    )
    assert page.resources[0].provider == "ibm"
    assert page.resources[0].resource_type == "service_instance"
    assert page.resources[0].location == "us-south"
    assert page.next_page_token == "opaque-cursor"
    assert "opaque-cursor" not in repr(page)
    search_url, search_request = client.calls[1]
    assert search_url.endswith("/v3/resources/search")
    assert search_request["params"]["account_id"] == ACCOUNT_ID
    assert search_request["params"]["limit"] == 40
    assert search_request["json"] == {
        "query": 'type:("service_instance" OR "bucket") AND region:("us-south" OR "eu-de")',
        "fields": ["crn", "name", "type", "region"],
    }
    assert search_request["headers"]["Authorization"] == "Bearer sensitive-token"
    await provider.aclose()
    assert client.closed
    await provider.aclose()


@pytest.mark.parametrize("scope", ["account OR *", "account123", "a" * 33])
async def test_rejects_bad_account_scope_before_http_calls(scope: str) -> None:
    client = FakeClient()
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )

    with pytest.raises(CloudConfigurationError, match="billing account ID"):
        await provider.list_resources(CloudInventoryQuery(scope=scope))

    assert client.calls == []
    await provider.aclose()


async def test_reuses_iam_token_across_pages() -> None:
    client = FakeClient()
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )

    await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))
    await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID, page_token="next"))

    assert sum(url.endswith("/identity/token") for url, _ in client.calls) == 1
    assert client.calls[-1][1]["json"]["search_cursor"] == "next"
    await provider.aclose()


async def test_maps_throttling_to_sanitized_retryable_error() -> None:
    client = FakeClient()
    client.search_response = FakeResponse(429, {"message": "contains private response details"})
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )

    with pytest.raises(CloudOperationError) as captured:
        await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))

    assert captured.value.code == "throttled"
    assert captured.value.retryable
    assert "private response details" not in str(captured.value)
    await provider.aclose()


async def test_maps_iam_rejection_without_exposing_provider_body() -> None:
    client = FakeClient()
    client.iam_response = FakeResponse(401, {"message": "private IAM response"})
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )

    with pytest.raises(CloudOperationError) as captured:
        await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))

    assert captured.value.code == "permission-denied"
    assert "private IAM response" not in str(captured.value)
    await provider.aclose()


async def test_maps_iam_service_failure_as_retryable() -> None:
    client = FakeClient()
    client.iam_response = FakeResponse(503, {})
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )

    with pytest.raises(CloudOperationError) as captured:
        await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))

    assert captured.value.code == "identity-unavailable"
    assert captured.value.retryable
    await provider.aclose()


async def test_maps_iam_transport_timeout_without_exposing_request_details() -> None:
    class TimedOutClient(FakeClient):
        async def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith("/identity/token"):
                raise httpx.ReadTimeout("private request details")
            return await super().post(url, **kwargs)

    client = TimedOutClient()
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )

    with pytest.raises(CloudOperationError) as captured:
        await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))

    assert captured.value.code == "identity-timeout"
    assert captured.value.retryable
    assert "private request details" not in str(captured.value)
    await provider.aclose()


async def test_rejects_malformed_iam_response() -> None:
    client = FakeClient()
    client.iam_response = FakeResponse(200, {"access_token": "token-without-expiry"})
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )

    with pytest.raises(CloudOperationError) as captured:
        await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))

    assert captured.value.code == "invalid-response"
    await provider.aclose()


async def test_missing_api_key_fails_before_network_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("IBMCLOUD_API_KEY", raising=False)
    client = FakeClient()
    provider = IBMCloudInventory(client_factory=lambda: client)

    with pytest.raises(CloudConfigurationError, match="IBMCLOUD_API_KEY"):
        await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))

    assert len(client.calls) == 0
    await provider.aclose()


async def test_rejects_malformed_global_search_page() -> None:
    client = FakeClient()
    client.search_response = FakeResponse(200, {"items": [{"name": "missing fields"}]})
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )

    with pytest.raises(CloudOperationError) as captured:
        await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))

    assert captured.value.code == "invalid-response"
    await provider.aclose()


@pytest.mark.parametrize("partial_data", [1, "partial"])
async def test_maps_or_rejects_partial_inventory_metadata(partial_data: Any) -> None:
    client = FakeClient()
    client.search_response = FakeResponse(
        200,
        {"items": [], "partial_data": partial_data},
    )
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )

    if partial_data == 1:
        page = await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))
        assert page.partial
    else:
        with pytest.raises(CloudOperationError) as captured:
            await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))
        assert captured.value.code == "invalid-response"
    await provider.aclose()


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "permission-denied"),
        (400, "configuration"),
        (404, "request-failed"),
        (503, "service-unavailable"),
    ],
)
async def test_maps_global_search_statuses(status: int, code: str) -> None:
    client = FakeClient()
    client.search_response = FakeResponse(status, {"message": "sensitive response"})
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )

    expected = CloudConfigurationError if code == "configuration" else CloudOperationError
    with pytest.raises(expected) as captured:
        await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))

    if isinstance(captured.value, CloudOperationError):
        assert captured.value.code == code
    assert "sensitive response" not in str(captured.value)
    await provider.aclose()


async def test_maps_global_search_transport_timeout() -> None:
    class TimedOutClient(FakeClient):
        async def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith("/v3/resources/search"):
                raise httpx.ReadTimeout("private response details")
            return await super().post(url, **kwargs)

    client = TimedOutClient()
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )

    with pytest.raises(CloudOperationError) as captured:
        await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))

    assert captured.value.code == "timeout"
    assert captured.value.retryable
    assert "private response details" not in str(captured.value)
    await provider.aclose()


async def test_closed_provider_rejects_new_calls() -> None:
    client = FakeClient()
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )
    await provider.aclose()

    with pytest.raises(CloudOperationError) as captured:
        await provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID))

    assert captured.value.code == "closed"


async def test_cancellation_propagates_and_releases_the_client() -> None:
    started = asyncio.Event()

    class CancelledSearchClient(FakeClient):
        async def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith("/v3/resources/search"):
                started.set()
                await asyncio.Event().wait()
            return await super().post(url, **kwargs)

    client = CancelledSearchClient()
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )
    request = asyncio.create_task(provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID)))
    await started.wait()
    request.cancel()

    with pytest.raises(asyncio.CancelledError):
        await request

    await provider.aclose()
    assert client.closed


def test_default_factory_creates_async_transport() -> None:
    provider = IBMCloudInventory()
    client = provider._default_client_factory()  # noqa: SLF001
    assert isinstance(client, httpx.AsyncClient)

    async def close() -> None:
        await client.aclose()

    asyncio.run(close())


def test_configuration_masks_credentials_and_rejects_http_endpoints() -> None:
    config = IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key"))
    assert "synthetic-key" not in repr(config)
    with pytest.raises(ValueError, match="HTTPS URL"):
        IBMCloudInventoryConfig(service_url="http://example.test")
    with pytest.raises(ValueError, match="query string"):
        IBMCloudInventoryConfig(service_url="https://example.test?account=private")


async def test_close_waits_for_active_inventory_call() -> None:
    started = asyncio.Event()
    release = asyncio.Event()

    class BlockingClient(FakeClient):
        async def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith("/v3/resources/search"):
                started.set()
                await release.wait()
            return await super().post(url, **kwargs)

    client = BlockingClient()
    provider = IBMCloudInventory(
        IBMCloudInventoryConfig(api_key=SecretStr("synthetic-key")),
        client_factory=lambda: client,
    )
    request = asyncio.create_task(provider.list_resources(CloudInventoryQuery(scope=ACCOUNT_ID)))
    await started.wait()
    closing = asyncio.create_task(provider.aclose())
    await asyncio.sleep(0)
    assert not closing.done()
    release.set()
    await request
    await closing
    assert client.closed
