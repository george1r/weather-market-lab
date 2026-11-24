"""Build as-of temperature features from FMI WFS multipoint observations."""

import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree

from experiments.download_fmi_efhk import NEIGHBOURS, STATIONS

_NS = {
    "gml": "http://www.opengis.net/gml/3.2",
    "gmlcov": "http://www.opengis.net/gmlcov/1.0",
    "swe": "http://www.opengis.net/swe/2.0",
}
FMI_FEATURES = (
    "airport_change_1h",
    "airport_change_3h",
    "harmaja_minus_airport",
    "kumpula_minus_airport",
    "roykka_minus_airport",
    "neighbours_mean_change_1h",
    "neighbours_mean_change_3h",
)
Temperatures = dict[tuple[str, datetime], float]


def load_temperatures(folder: Path) -> Temperatures:
    values: Temperatures = {}
    files = sorted(folder.glob("fmi-*.xml"))
    if not files:
        raise ValueError(f"No FMI XML files found in {folder}")
    gml_id = f"{{{_NS['gml']}}}id"
    for path in files:
        root = ElementTree.parse(path)
        for coverage in root.findall(".//gmlcov:MultiPointCoverage", _NS):
            positions = coverage.findtext(".//gmlcov:positions", "", _NS).split()
            rows = coverage.findtext(".//gml:doubleOrNilReasonTupleList", "", _NS)
            names = [
                field.attrib["name"] for field in coverage.findall(".//swe:field", _NS)
            ]
            if "t2m" not in names:
                raise ValueError(f"{path}: missing t2m field")
            t2m = names.index("t2m")
            measurements = [line.split() for line in rows.splitlines() if line.strip()]
            if len(positions) != 3 * len(measurements):
                raise ValueError(f"{path}: FMI dimensions disagree")
            station_by_position = {
                tuple(
                    map(float, point.findtext("gml:pos", "", _NS).split())
                ): point.attrib[gml_id].removeprefix("point-")
                for point in root.findall(".//gml:Point", _NS)
                if point.attrib.get(gml_id, "").startswith("point-")
            }
            for index, row in enumerate(measurements):
                lat, lon, unix_time = map(float, positions[index * 3 : index * 3 + 3])
                station = station_by_position[(lat, lon)]
                temperature = float(row[t2m])
                if station not in STATIONS or not math.isfinite(temperature):
                    continue
                stamp = datetime.fromtimestamp(unix_time, UTC)
                key = (station, stamp)
                if values.setdefault(key, temperature) != temperature:
                    raise ValueError(f"{path}: conflicting FMI values for {key}")
    if not values:
        raise ValueError(f"No finite FMI temperatures found in {folder}")
    return values


def features_at(
    values: Temperatures, cutoff: datetime, delay_minutes: int
) -> tuple[float, ...] | None:
    if cutoff.utcoffset() is None or delay_minutes < 0:
        raise ValueError("Expected a time zone and a nonnegative observation delay")
    latest = cutoff.astimezone(UTC) - timedelta(minutes=delay_minutes)
    latest = latest.replace(minute=latest.minute // 10 * 10, second=0, microsecond=0)
    try:
        now, one_hour, three_hours = (
            [values[(station, latest - timedelta(hours=hours))] for station in STATIONS]
            for hours in (0, 1, 3)
        )
    except KeyError:
        return None
    return (
        now[0] - one_hour[0],
        now[0] - three_hours[0],
        *(value - now[0] for value in now[1:]),
        sum(a - b for a, b in zip(now[1:], one_hour[1:], strict=True))
        / len(NEIGHBOURS),
        sum(a - b for a, b in zip(now[1:], three_hours[1:], strict=True))
        / len(NEIGHBOURS),
    )
