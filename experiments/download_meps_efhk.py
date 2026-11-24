"""Download one EFHK grid cell from the five members of archived MEPS runs."""

import argparse
import re
import time
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from weather_market_lab.metar import HELSINKI

THREDDS = "https://thredds.met.no/thredds"
ARCHIVE = "meps25epsarchive"
_CATALOG_NS = {"t": "http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0"}
_MEMBER = re.compile(r"meps_mbr\d{3}_sfc_\d{8}T12Z\.ncml")


def read_url(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "weather-market-lab/0.1"})
    with urlopen(request, timeout=60) as response:
        return response.read()


def forecast_members(catalog_file: Path, day: date, *, historical_training: bool):
    init = datetime.combine(day - timedelta(days=1), clock(12), tzinfo=UTC)
    first_cutoff = datetime.combine(day, clock(6), tzinfo=HELSINKI)
    members = [
        item
        for item in ElementTree.parse(catalog_file).findall(".//t:dataset", _CATALOG_NS)
        if _MEMBER.fullmatch(item.attrib.get("name", ""))
    ]
    if len(members) != 5:
        raise ValueError(f"{day}: expected five members in the 12 UTC cycle")
    for member in members:
        modified = datetime.fromisoformat(member.findtext("t:date", "", _CATALOG_NS))
        if not historical_training and not init <= modified <= first_cutoff:
            raise ValueError(f"{day}: catalogue time is outside the forecast window")
    return members


def download_day(
    day: date, archive: Path, *, historical_training: bool = False
) -> None:
    init = datetime.combine(day - timedelta(days=1), clock(12), tzinfo=UTC)
    directory = init.strftime("%Y/%m/%d/%H")
    folder = archive / day.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    catalog_file = folder / "catalog.xml"
    if not catalog_file.exists():
        catalog_file.write_bytes(
            read_url(f"{THREDDS}/catalog/{ARCHIVE}/{directory}/catalog.xml")
        )
    members = forecast_members(
        catalog_file, day, historical_training=historical_training
    )
    valid_start = datetime.combine(day, clock(0), tzinfo=HELSINKI).astimezone(UTC)
    first = int((valid_start - init).total_seconds() // 3600)
    # Autumn 2026 experiment covers 24-hour local days.
    valid_end = datetime.combine(day + timedelta(days=1), clock(0), tzinfo=HELSINKI)
    if valid_end.astimezone(UTC) - valid_start != timedelta(hours=24):
        raise ValueError(f"{day}: expected a 24-hour Helsinki day")
    window = f"[{first}:1:{first + 23}]"
    constraint = quote(
        f"forecast_reference_time,time{window},"
        "latitude.latitude[417:1:417][643:1:643],"
        "longitude.longitude[417:1:417][643:1:643],"
        f"air_temperature_2m.air_temperature_2m{window}[0:1:0][417:1:417][643:1:643]",
        safe="",
    )
    for member in members:
        path = folder / (member.attrib["name"] + ".txt")
        if not path.exists():
            product = f"{THREDDS}/dodsC/{member.attrib['urlPath']}.ascii?{constraint}"
            data = read_url(product)
            if b"air_temperature_2m[24][1][1][1]" not in data:
                raise ValueError(
                    f"{day}: archive response lacks the hourly temperature array"
                )
            path.write_bytes(data)
            # The archive requests that clients avoid parallel OPeNDAP sessions.
            time.sleep(0.25)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("dates", nargs="+", type=date.fromisoformat)
    parser.add_argument(
        "--historical-training",
        action="store_true",
        help="Permit later archive modification times for training inputs only.",
    )
    args = parser.parse_args()
    for day in args.dates:
        download_day(day, args.archive, historical_training=args.historical_training)
        print(f"{day} · five members available", flush=True)


if __name__ == "__main__":
    main()
