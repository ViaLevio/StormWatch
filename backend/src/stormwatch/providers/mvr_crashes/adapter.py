"""Locate and download the Ministry of the Interior accident CSV on the national open-data portal.

The portal replaces the CSV resource when it refreshes, so the resource identifier is looked up
from the dataset on every run instead of being stored. The dataset is published under the CC0
terms of use (verified through the portal's terms-of-use record, id 1).
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import httpx

from stormwatch.providers.base import ProviderResponseInvalid
from stormwatch.providers.http import fetch
from stormwatch.providers.mvr_crashes.parser import PROVIDER

PRODUCT = "road-crashes"
PORTAL = "https://data.egov.bg"
DATASET_URI = "4b948dd7-c9ef-4239-b2de-9b8e1c312467"
ATTRIBUTION = "Ministry of the Interior of Bulgaria, open data (CC0) via data.egov.bg"
LICENSE_ID = "CC0-1.0"
SOURCE_URL = f"{PORTAL}/data/view/{DATASET_URI}"
# The portal builds the file on request. A full download took about a minute when measured.
DOWNLOAD_TIMEOUT_SECONDS = 300.0
LISTING_TIMEOUT_SECONDS = 20.0
MAX_LISTING_BYTES = 2_000_000
MAX_DOWNLOAD_BYTES = 64_000_000


@dataclass(frozen=True)
class CrashDownload:
    content: bytes
    resource_uri: str
    retrieved_at: datetime


class MvrCrashSource:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        portal: str = PORTAL,
        dataset_uri: str = DATASET_URI,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.client = client
        self.portal = portal.rstrip("/")
        self.dataset_uri = dataset_uri
        self.clock = clock

    async def resource_uri(self) -> str:
        body = await fetch(
            self.client,
            f"{self.portal}/api/listResources",
            provider=PROVIDER,
            params={},
            accept="application/json",
            timeout_seconds=LISTING_TIMEOUT_SECONDS,
            max_bytes=MAX_LISTING_BYTES,
            now=self.clock(),
            method="POST",
            json_body={"criteria": {"dataset_uri": self.dataset_uri}},
        )
        try:
            payload = json.loads(body.content)
            resources = payload["resources"] if payload.get("success") is True else []
            candidates = [
                (str(item["created_at"]), str(UUID(str(item["uri"]))))
                for item in resources
                if str(item.get("file_format", "")).upper() == "CSV"
                and item.get("dataset_uri") == self.dataset_uri
            ]
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ProviderResponseInvalid("Crash dataset listing is malformed") from None
        if not candidates:
            raise ProviderResponseInvalid("Crash dataset has no CSV resource")
        # Timestamps are fixed-width "YYYY-MM-DD HH:MM:SS", so text order is time order.
        return max(candidates)[1]

    async def download(self) -> CrashDownload:
        uri = await self.resource_uri()
        body = await fetch(
            self.client,
            f"{self.portal}/resource/download/{uri}/csv",
            provider=PROVIDER,
            params={},
            accept="text/csv",
            timeout_seconds=DOWNLOAD_TIMEOUT_SECONDS,
            max_bytes=MAX_DOWNLOAD_BYTES,
            now=self.clock(),
        )
        if body.content_type != "text/csv":
            raise ProviderResponseInvalid("Crash dataset download was not CSV")
        return CrashDownload(body.content, uri, self.clock())
