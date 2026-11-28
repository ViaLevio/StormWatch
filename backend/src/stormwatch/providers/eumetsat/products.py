"""Supported EUMETView products, frame identities and WMS time dimensions."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from stormwatch.domain.models import Bounds
from stormwatch.normalization.times import parse_utc
from stormwatch.providers.base import TimeWindow

MAX_FRAMES = 144


@dataclass(frozen=True)
class EumetsatProduct:
    id: str
    slug: str
    title: str
    attribution: str
    source_url: str
    stale_after: timedelta


PRODUCTS = {
    product.id: product
    for product in (
        EumetsatProduct(
            id="mtg_fd:rgb_geocolour",
            slug="mtg-fd-rgb-geocolour",
            title="MTG FCI GeoColour RGB, 0° full disc",
            attribution="EUMETSAT, NASA",
            source_url=(
                "https://view.eumetsat.int/productviewer/productDetails/"
                "mtg_fd%3Argb_geocolour?v=default"
            ),
            stale_after=timedelta(minutes=45),
        ),
    )
}

FRAME_TIME = "%Y%m%dT%H%M%SZ"
DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")


def frame_id(product: EumetsatProduct, at: datetime) -> str:
    return f"eumetsat-{product.slug}-{at.astimezone(UTC).strftime(FRAME_TIME)}"


def parse_frame_id(product: EumetsatProduct, value: str) -> datetime:
    prefix = f"eumetsat-{product.slug}-"
    if not value.startswith(prefix):
        raise ValueError("Frame does not belong to the product")
    return datetime.strptime(value.removeprefix(prefix), FRAME_TIME).replace(tzinfo=UTC)


def parse_duration(value: str) -> timedelta:
    match = DURATION.fullmatch(value.strip())
    if not match or value.strip() in {"P", "PT"}:
        raise ValueError("Unsupported ISO-8601 period")
    days, hours, minutes, seconds = (int(part or 0) for part in match.groups())
    period = timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)
    if period <= timedelta(0):
        raise ValueError("Period must be positive")
    return period


@dataclass(frozen=True)
class TimeSeries:
    """One WMS time-dimension entry: a single instant or a regular start/end/period interval.

    A regular interval is the catalog's advertisement. It does not prove every slot was produced.
    """

    start: datetime
    end: datetime
    period: timedelta | None

    def contains(self, at: datetime) -> bool:
        if not self.start <= at <= self.end:
            return False
        return self.period is None or (at - self.start) % self.period == timedelta(0)

    def latest(self, window: TimeWindow, limit: int) -> list[datetime]:
        first, last = max(self.start, window.start), min(self.end, window.end)
        if first > last:
            return []
        if self.period is None:
            return [self.start]
        at = self.start + (last - self.start) // self.period * self.period
        times: list[datetime] = []
        while at >= first and len(times) < limit:
            times.append(at)
            at -= self.period
        return times


def parse_time_dimension(text: str) -> list[TimeSeries]:
    series = []
    for entry in filter(None, (part.strip() for part in text.split(","))):
        parts = entry.split("/")
        if len(parts) == 1:
            at = parse_utc(parts[0])
            series.append(TimeSeries(at, at, None))
        elif len(parts) == 3:
            start, end = parse_utc(parts[0]), parse_utc(parts[1])
            if end < start:
                raise ValueError("Time interval ends before it starts")
            series.append(TimeSeries(start, end, parse_duration(parts[2])))
        else:
            raise ValueError("Unsupported time dimension entry")
    if not series:
        raise ValueError("The layer advertised no times")
    return series


@dataclass(frozen=True)
class LayerCatalog:
    coverage: Bounds
    times: tuple[TimeSeries, ...]

    def advertises(self, at: datetime) -> bool:
        return any(series.contains(at) for series in self.times)

    def frame_times(self, window: TimeWindow, limit: int = MAX_FRAMES) -> list[datetime]:
        """The latest advertised times inside the window, oldest first."""
        times = {at for series in self.times for at in series.latest(window, limit)}
        return sorted(times)[-limit:]
