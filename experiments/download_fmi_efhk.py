"""Cache FMI ten-minute temperature observations at EFHK and nearby stations."""

import argparse
from datetime import date, datetime, time, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from weather_market_lab.metar import HELSINKI

FMI_URL = "https://opendata.fmi.fi/wfs"
AIRPORT = "100968"
NEIGHBOURS = ("100996", "101004", "101149")
STATIONS = (AIRPORT, *NEIGHBOURS)
WFS = "{http://www.opengis.net/wfs/2.0}"


def download(folder: Path, start: date, stop: date) -> None:
    if start >= stop:
        raise ValueError("The exclusive stop date must follow the start date")
    folder.mkdir(parents=True, exist_ok=True)
    while start < stop:
        end = min(start + timedelta(days=5), stop)
        path = folder / f"fmi-{start}-{end}.xml"
        if not path.exists():
            args = {
                "service": "WFS",
                "version": "2.0.0",
                "request": "getFeature",
                "storedquery_id": "fmi::observations::weather::multipointcoverage",
                "fmisid": ",".join(STATIONS),
                "starttime": datetime.combine(start, time(), HELSINKI).isoformat(),
                "endtime": (
                    datetime.combine(end, time(), HELSINKI) - timedelta(minutes=10)
                ).isoformat(),
                "timestep": 10,
                "parameters": "t2m",
            }
            request = Request(
                f"{FMI_URL}?{urlencode(args)}",
                headers={"User-Agent": "weather-market-lab/0.1"},
            )
            with urlopen(request, timeout=40) as response:
                payload = response.read()
            if ElementTree.fromstring(payload).tag != f"{WFS}FeatureCollection":
                raise ValueError(f"{start}: FMI returned an unexpected response")
            path.write_bytes(payload)
        start = end


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("stop", type=date.fromisoformat, help="Exclusive local date")
    args = parser.parse_args()
    download(args.folder, args.start, args.stop)


if __name__ == "__main__":
    main()
