"""Extract the EFHK local-day maximum from one raw AWC response."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

HELSINKI = ZoneInfo("Europe/Helsinki")

_HEADER = re.compile(
    r"(?:METAR )?(?:COR )?(?P<station>[A-Z][A-Z0-9]{3}) "
    r"(?:COR )?(?P<day>[0-9]{2})(?P<hour>[0-9]{2})(?P<minute>[0-9]{2})Z"
    r"(?: (?P<report>.*))?"
)
_T_REMARK = re.compile(r"T(?P<sign>[01])(?P<tenths>[0-9]{3})[0-9]{4}")
_BODY_TEMPERATURE = re.compile(r"(?P<degrees>M?[0-9]{2})/(?:M?[0-9]{2}|//)?")

TemperatureSource = Literal["remark", "body"]


class AmbiguousObservationError(ValueError):
    """The snapshot contains multiple versions for a single observation time."""


@dataclass(frozen=True)
class Observation:
    observed_at: datetime
    temperature_tenths_c: int | None
    temperature_source: TemperatureSource | None
    report: str


@dataclass(frozen=True)
class SnapshotMaximum:
    local_date: date
    routine_reports: int
    reports_with_temperature: int
    maximum: Observation | None

    @property
    def rounded_maximum_c(self) -> int | None:
        if self.maximum is None or self.maximum.temperature_tenths_c is None:
            return None
        # Exact half degrees round toward the greater integer, even below zero.
        return (self.maximum.temperature_tenths_c + 5) // 10


def _observation_time(
    header: re.Match[str], window_start: datetime, window_end: datetime
) -> datetime:
    # DDHHMMZ omits month and year. A window shorter than 28 days gives
    # at most one matching timestamp in the months at its two ends.
    for anchor in (window_start, window_end):
        try:
            candidate = datetime(
                anchor.year,
                anchor.month,
                int(header["day"]),
                int(header["hour"]),
                int(header["minute"]),
                tzinfo=UTC,
            )
        except ValueError:
            continue
        if window_start <= candidate <= window_end:
            return candidate

    timestamp = f"{header['day']}{header['hour']}{header['minute']}Z"
    raise ValueError(f"invalid or out-of-window observation time: {timestamp}")


def _temperature(report: str) -> tuple[int | None, TemperatureSource | None]:
    body, _, remarks = f" {report} ".partition(" RMK ")
    for section, pattern, source in (
        (remarks, _T_REMARK, "remark"),
        (body, _BODY_TEMPERATURE, "body"),
    ):
        matches = [
            match for token in section.split() if (match := pattern.fullmatch(token))
        ]
        if len(matches) > 1:
            raise ValueError(f"multiple {source} temperature groups")
        if not matches:
            continue
        match = matches[0]
        if source == "remark":
            sign = -1 if match["sign"] == "1" else 1
            return sign * int(match["tenths"]), "remark"
        return 10 * int(match["degrees"].replace("M", "-")), "body"

    return None, None


def resolve_snapshot(
    raw: str, *, local_date: date, window_end: datetime, window_hours: int = 30
) -> SnapshotMaximum:
    """Summarize one AWC snapshot, using its query bounds to date the reports.

    Query bounds describe observation time. The caller supplies the version of
    the response shown at the desired read time. A missing maximum represents
    missing evidence from this snapshot.
    """
    if window_end.utcoffset() is None:
        raise ValueError("window_end must include a UTC offset")
    if not 0 < window_hours < 28 * 24:
        raise ValueError("window_hours must be positive and less than 28 days")
    window_end = window_end.astimezone(UTC)
    window_start = window_end - timedelta(hours=window_hours)

    observations: dict[datetime, Observation] = {}
    for number, line in enumerate(raw.splitlines(), start=1):
        report = " ".join(line.strip().removesuffix("=").split())
        if not report or report.split(maxsplit=1)[0] == "SPECI":
            continue
        header = _HEADER.fullmatch(report)
        if header is None:
            raise ValueError(f"line {number}: expected a raw METAR report")
        if header["station"] != "EFHK":
            continue
        try:
            observed_at = _observation_time(header, window_start, window_end)
            if observed_at.astimezone(HELSINKI).date() != local_date:
                continue
            temperature, source = _temperature(header["report"] or "")
        except ValueError as exc:
            raise ValueError(f"line {number}: {exc}") from exc

        observation = Observation(observed_at, temperature, source, report)
        previous = observations.setdefault(observed_at, observation)
        if previous != observation:
            raise AmbiguousObservationError(
                f"line {number}: multiple versions for {observed_at.isoformat()}"
            )

    maximum = None
    maximum_tenths = None
    reports_with_temperature = 0
    for observed_at in sorted(observations):
        observation = observations[observed_at]
        temperature = observation.temperature_tenths_c
        if temperature is None:
            continue
        reports_with_temperature += 1
        if maximum_tenths is None or temperature > maximum_tenths:
            maximum = observation
            maximum_tenths = temperature

    return SnapshotMaximum(
        local_date, len(observations), reports_with_temperature, maximum
    )
