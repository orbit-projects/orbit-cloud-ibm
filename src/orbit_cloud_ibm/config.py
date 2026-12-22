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
"""Validated IBM Cloud Global Search adapter settings."""

from __future__ import annotations

import math
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator


class IBMCloudInventoryConfig(BaseModel):
    """Request limits and optional IBM Cloud API key.

    If ``api_key`` is omitted, the adapter reads ``IBMCLOUD_API_KEY`` at the first request.
    Credentials are excluded from model repr output. Custom endpoints must use HTTPS.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    api_key: SecretStr | None = Field(default=None, repr=False)
    service_url: str = "https://api.global-search-tagging.cloud.ibm.com"
    iam_url: str = "https://iam.cloud.ibm.com/identity/token"
    request_timeout_seconds: float = Field(default=30.0, gt=0, le=300)
    max_concurrency: int = Field(default=8, ge=1, le=32)

    @model_validator(mode="after")
    def validate_settings(self) -> IBMCloudInventoryConfig:
        """Reject non-finite timeout values and unsafe endpoint URLs."""
        if not math.isfinite(self.request_timeout_seconds):
            raise ValueError("request_timeout_seconds must be finite.")
        for field, value in (("service_url", self.service_url), ("iam_url", self.iam_url)):
            parsed = urlsplit(value)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                raise ValueError(f"{field} must be an HTTPS URL without embedded credentials.")
            if parsed.query or parsed.fragment:
                raise ValueError(f"{field} cannot contain a query string or fragment.")
        return self


__all__ = ["IBMCloudInventoryConfig"]
