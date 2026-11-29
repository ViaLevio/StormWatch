"""Parse the Ministry of the Interior road-accident CSV into validated records.

The file is UTF-8 with a byte-order mark. Coordinates are decimal degrees even though the
dataset description names the Bulgarian BGS2005 system. BGS2005 follows ETRS89, which differs
from WGS84 by well under a metre, far below the precision this feature needs, so no
reprojection is applied. Rows with unusable data are skipped and counted, never repaired.
"""

import csv
import hashlib
import io
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from math import isfinite
from zoneinfo import ZoneInfo

from stormwatch.domain.crashes import CrashRecord
from stormwatch.providers.base import ProviderResponseInvalid

PROVIDER = "bg-mvr"
LOCAL_TIME = ZoneInfo("Europe/Sofia")
# Generous box around Bulgaria: west, south, east, north. Rows outside it are source errors.
BULGARIA_BOUNDS = (22.3, 41.2, 28.7, 44.3)
MAX_ROWS = 500_000
REQUIRED_COLUMNS = frozenset(
    {
        "diedcount",
        "injuredcount",
        "participantcount",
        "crashtype",
        "ptp_roadclass",
        "region",
        "municipality",
        "latitude",
        "longitude",
        "ismajor",
        "crashdatetime",
    }
)
FIELDS_FOR_ID = (
    "crashdatetime",
    "latitude",
    "longitude",
    "diedcount",
    "injuredcount",
    "participantcount",
    "crashtype",
    "ptp_roadclass",
    "region",
    "municipality",
    "ismajor",
)


@dataclass
class ParseSummary:
    """Row counts only. Individual rows are never logged."""

    rows: int = 0
    accepted: int = 0
    missing_coordinates: int = 0
    outside_bulgaria: int = 0
    invalid: int = 0
    future: int = 0
    duplicates: int = 0

    @property
    def skipped(self) -> int:
        return self.rows - self.accepted


@dataclass(frozen=True)
class ParseResult:
    records: list[CrashRecord] = field(default_factory=list)
    summary: ParseSummary = field(default_factory=ParseSummary)


def parse_crashes(content: bytes, *, now: datetime) -> ParseResult:
    if now.utcoffset() is None:
        raise ValueError("now must include an offset")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ProviderResponseInvalid("Crash dataset is not UTF-8 text") from None
    reader = csv.DictReader(io.StringIO(text, newline=""))
    try:
        columns = set(reader.fieldnames or ())
    except csv.Error:
        raise ProviderResponseInvalid("Crash dataset is not valid CSV") from None
    if not REQUIRED_COLUMNS <= columns:
        raise ProviderResponseInvalid("Crash dataset columns changed")

    summary = ParseSummary()
    records: list[CrashRecord] = []
    seen: set[str] = set()
    limit = now.astimezone(UTC) + timedelta(days=1)
    try:
        for row in reader:
            summary.rows += 1
            if summary.rows > MAX_ROWS:
                raise ProviderResponseInvalid("Crash dataset exceeded the row limit")
            values = {name: (row.get(name) or "").strip() for name in REQUIRED_COLUMNS}
            outcome = _record(values, limit)
            if isinstance(outcome, str):
                setattr(summary, outcome, getattr(summary, outcome) + 1)
            elif outcome.id in seen:
                summary.duplicates += 1
            else:
                seen.add(outcome.id)
                records.append(outcome)
    except csv.Error:
        raise ProviderResponseInvalid("Crash dataset is not valid CSV") from None
    summary.accepted = len(records)
    if not records:
        raise ProviderResponseInvalid("Crash dataset has no usable records")
    return ParseResult(records, summary)


def _record(values: dict[str, str], limit: datetime) -> CrashRecord | str:
    """Return a record, or the name of the summary counter that explains the skip."""
    if not values["latitude"] or not values["longitude"]:
        return "missing_coordinates"
    try:
        latitude = float(values["latitude"])
        longitude = float(values["longitude"])
        fatalities = int(values["diedcount"])
        injuries = int(values["injuredcount"])
        participants = int(values["participantcount"])
        local = datetime.strptime(values["crashdatetime"], "%Y-%m-%d %H:%M:%S")
        major = {"0": False, "1": True}[values["ismajor"]]
    except (ValueError, KeyError):
        return "invalid"
    if not (isfinite(latitude) and isfinite(longitude)) or min(fatalities, injuries) < 0:
        return "invalid"
    if participants < 0:
        return "invalid"
    west, south, east, north = BULGARIA_BOUNDS
    if not (south <= latitude <= north and west <= longitude <= east):
        return "outside_bulgaria"
    occurred_at = local.replace(tzinfo=LOCAL_TIME).astimezone(UTC)
    if occurred_at > limit:
        return "future"
    digest = hashlib.sha256("\x1f".join(values[name] for name in FIELDS_FOR_ID).encode())
    return CrashRecord(
        id=digest.hexdigest()[:32],
        occurred_at=occurred_at,
        longitude=longitude,
        latitude=latitude,
        fatalities=fatalities,
        injuries=injuries,
        participants=participants,
        crash_type=values["crashtype"],
        road_class=values["ptp_roadclass"] or None,
        region=values["region"],
        municipality=values["municipality"],
        is_major=major,
    )
