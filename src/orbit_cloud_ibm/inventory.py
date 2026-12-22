# Copyright 2026-present Orbit Contributors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Asynchronous, read-only IBM Cloud Global Search adapter."""

from __future__ import annotations

import asyncio
import os
import re
import time
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from typing import Any, Protocol, cast

import httpx
from orbit_cloud import (
    CloudConfigurationError,
    CloudInventoryPage,
    CloudInventoryQuery,
    CloudOperationError,
    CloudResource,
)

from orbit_cloud_ibm.config import IBMCloudInventoryConfig

_ACCOUNT_ID = re.compile(r"[A-Za-z0-9.]{1,128}\Z")
_RESOURCE_FIELDS = ["crn", "name", "type", "region"]


class _HTTPResponse(Protocol):
    status_code: int
    headers: Mapping[str, str]

    def json(self) -> Any:
        """Decode a successful JSON response."""


class _HTTPClient(Protocol):
    async def post(self, url: str, **kwargs: Any) -> _HTTPResponse:
        """Send a bounded POST request."""

    async def aclose(self) -> None:
        """Release HTTP transport resources."""


def _lucene_value(value: str) -> str:
    """Quote a provider filter value as one Lucene phrase."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _build_query(query: CloudInventoryQuery) -> str:
    """Translate portable type/location filters into a bounded Lucene expression."""
    clauses: list[str] = []
    if query.resource_types:
        values = " OR ".join(_lucene_value(value) for value in query.resource_types)
        clauses.append(f"type:({values})")
    if query.locations:
        values = " OR ".join(_lucene_value(value) for value in query.locations)
        clauses.append(f"region:({values})")
    return " AND ".join(clauses) if clauses else "*"


class IBMCloudInventory:
    """Search resources visible to one IBM Cloud billing account.

    ``scope`` in :class:`CloudInventoryQuery` is an IBM Cloud billing account ID. This adapter
    reads the account's accessible Global Search records and exposes only the provider-neutral
    resource ID, type, name, and region. It never provisions or changes cloud resources.

    The HTTP client is created lazily and shared up to ``max_concurrency``. ``aclose()`` blocks
    new calls, waits for active calls to finish, and closes the owned transport. Caller
    cancellation propagates through the IAM and inventory requests.
    """

    def __init__(
        self,
        config: IBMCloudInventoryConfig | None = None,
        *,
        client_factory: Callable[[], _HTTPClient] | None = None,
    ) -> None:
        self.config = config or IBMCloudInventoryConfig()
        self._client_factory = client_factory or self._default_client_factory
        self._client: _HTTPClient | None = None
        self._client_lock = asyncio.Lock()
        self._token_lock = asyncio.Lock()
        self._condition = asyncio.Condition()
        self._semaphore = asyncio.Semaphore(self.config.max_concurrency)
        self._active = 0
        self._closing = False
        self._closed = False
        self._access_token: str | None = None
        self._token_expiry = 0.0

    def _default_client_factory(self) -> _HTTPClient:
        """Create an HTTPS-only async HTTP client with a finite request timeout."""
        return cast(
            _HTTPClient,
            httpx.AsyncClient(
                timeout=self.config.request_timeout_seconds,
                follow_redirects=False,
            ),
        )

    async def _get_client(self) -> _HTTPClient:
        async with self._client_lock:
            if self._client is None:
                self._client = self._client_factory()
            return self._client

    @asynccontextmanager
    async def _use_client(self) -> AsyncIterator[_HTTPClient]:
        async with self._condition:
            if self._closing or self._closed:
                raise CloudOperationError("closed", "IBM Cloud inventory provider is closed.")
            self._active += 1
        try:
            async with self._semaphore:
                yield await self._get_client()
        finally:
            async with self._condition:
                self._active -= 1
                self._condition.notify_all()

    async def _get_access_token(self, client: _HTTPClient) -> str:
        """Obtain or reuse an IBM IAM bearer token without exposing its value."""
        now = time.monotonic()
        if self._access_token is not None and now < self._token_expiry - 60:
            return self._access_token
        async with self._token_lock:
            now = time.monotonic()
            if self._access_token is not None and now < self._token_expiry - 60:
                return self._access_token
            api_key = (
                self.config.api_key.get_secret_value()
                if self.config.api_key is not None
                else os.environ.get("IBMCLOUD_API_KEY")
            )
            if not api_key:
                raise CloudConfigurationError(
                    "Set IBMCloudInventoryConfig.api_key or IBMCLOUD_API_KEY."
                )
            try:
                response = await client.post(
                    self.config.iam_url,
                    data={
                        "grant_type": "urn:ibm:params:oauth:grant-type:apikey",
                        "apikey": api_key,
                    },
                    headers={"Accept": "application/json"},
                    timeout=self.config.request_timeout_seconds,
                )
            except httpx.TimeoutException:
                raise CloudOperationError(
                    "identity-timeout", "IBM IAM token request timed out.", retryable=True
                ) from None
            except httpx.HTTPError:
                raise CloudOperationError(
                    "identity-unavailable", "IBM IAM token service is unavailable.", retryable=True
                ) from None
            if response.status_code in (401, 403):
                raise CloudOperationError(
                    "permission-denied", "IBM IAM rejected the configured credentials."
                )
            if response.status_code == 429 or response.status_code >= 500:
                raise CloudOperationError(
                    "identity-unavailable",
                    "IBM IAM could not issue an access token.",
                    retryable=True,
                )
            if not 200 <= response.status_code < 300:
                raise CloudOperationError(
                    "identity-failed", "IBM IAM could not issue an access token."
                )
            try:
                payload = response.json()
            except ValueError:
                raise CloudOperationError(
                    "invalid-response", "IBM IAM returned an invalid response."
                ) from None
            if not isinstance(payload, dict):
                raise CloudOperationError(
                    "invalid-response", "IBM IAM returned an invalid response."
                )
            token = payload.get("access_token")
            expires_in = payload.get("expires_in")
            if (
                not isinstance(token, str)
                or not token
                or isinstance(expires_in, bool)
                or not isinstance(expires_in, int)
                or expires_in <= 0
            ):
                raise CloudOperationError(
                    "invalid-response", "IBM IAM returned an invalid response."
                )
            self._access_token = token
            self._token_expiry = time.monotonic() + expires_in
            return token

    async def list_resources(self, query: CloudInventoryQuery) -> CloudInventoryPage:
        """Return one Global Search page for an IBM Cloud account ID."""
        if _ACCOUNT_ID.fullmatch(query.scope) is None:
            raise CloudConfigurationError("scope must be an IBM Cloud billing account ID.")
        try:
            async with asyncio.timeout(self.config.request_timeout_seconds):
                async with self._use_client() as client:
                    token = await self._get_access_token(client)
                    response = await client.post(
                        f"{self.config.service_url.rstrip('/')}/v3/resources/search",
                        params={
                            "account_id": query.scope,
                            "limit": query.page_size,
                            "timeout": max(1, int(self.config.request_timeout_seconds * 1000)),
                        },
                        json={
                            "query": _build_query(query),
                            "fields": _RESOURCE_FIELDS,
                            **({"search_cursor": query.page_token} if query.page_token else {}),
                        },
                        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
                        timeout=self.config.request_timeout_seconds,
                    )
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            raise CloudOperationError(
                "timeout", "IBM Cloud inventory request timed out.", retryable=True
            ) from None
        except httpx.TimeoutException:
            raise CloudOperationError(
                "timeout", "IBM Cloud inventory request timed out.", retryable=True
            ) from None
        except httpx.HTTPError:
            raise CloudOperationError(
                "service-unavailable", "IBM Cloud inventory service is unavailable.", retryable=True
            ) from None

        if response.status_code in (401, 403):
            raise CloudOperationError(
                "permission-denied", "IBM Cloud denied the inventory request."
            )
        if response.status_code == 429:
            raise CloudOperationError(
                "throttled", "IBM Cloud limited the inventory request.", retryable=True
            )
        if response.status_code >= 500:
            raise CloudOperationError(
                "service-unavailable", "IBM Cloud inventory service is unavailable.", retryable=True
            )
        if response.status_code == 400:
            raise CloudConfigurationError("IBM Cloud rejected the inventory query.")
        if not 200 <= response.status_code < 300:
            raise CloudOperationError("request-failed", "IBM Cloud inventory request failed.")
        try:
            payload = response.json()
        except ValueError:
            raise CloudOperationError(
                "invalid-response", "IBM Cloud returned an invalid inventory page."
            ) from None
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise CloudOperationError(
                "invalid-response", "IBM Cloud returned an invalid inventory page."
            )
        try:
            resources = tuple(
                CloudResource(
                    provider="ibm",
                    resource_id=item["crn"],
                    resource_type=item["type"],
                    name=item.get("name"),
                    location=item.get("region"),
                )
                for item in payload["items"]
                if isinstance(item, dict)
            )
            if len(resources) != len(payload["items"]):
                raise ValueError("resource entries must be objects")
            cursor = payload.get("search_cursor")
            partial_value = payload.get("partial_data", 0)
            if (
                isinstance(partial_value, bool)
                or not isinstance(partial_value, int)
                or partial_value < 0
            ):
                raise ValueError("partial result flag must be a non-negative integer")
            partial = partial_value != 0
            return CloudInventoryPage(
                resources=resources,
                next_page_token=cursor,
                partial=partial,
            )
        except (KeyError, TypeError, ValueError):
            raise CloudOperationError(
                "invalid-response", "IBM Cloud returned an invalid inventory page."
            ) from None

    async def aclose(self) -> None:
        """Stop new requests, wait for active calls, and close the owned HTTP transport."""
        async with self._condition:
            if self._closed:
                return
            self._closing = True
            await self._condition.wait_for(lambda: self._active == 0)
            client = self._client
        if client is not None:
            try:
                await client.aclose()
            except Exception:
                raise CloudOperationError(
                    "close-failed", "IBM Cloud HTTP transport could not be closed."
                ) from None
        async with self._condition:
            self._access_token = None
            self._closed = True


__all__ = ["IBMCloudInventory"]
