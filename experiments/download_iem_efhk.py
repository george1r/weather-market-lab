"""Download the seasonal IEM METAR inputs for the EFHK nowcast experiment."""

import argparse
import csv
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

IEM_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    folder = parser.parse_args().output_dir
    folder.mkdir(parents=True, exist_ok=True)
    for year in range(2020, 2027):
        output = folder / f"iem-{year}.csv"
        if output.exists():
            continue
        end_month, end_day = (11, 23) if year == 2026 else (12, 9)
        params = {
            "station": "EFHK",
            "network": "FI__ASOS",
            "data": "metar",
            "year1": year,
            "month1": 11,
            "day1": 7,
            "year2": year,
            "month2": end_month,
            "day2": end_day,
            "tz": "Europe/Helsinki",
            "format": "onlycomma",
            "latlon": "no",
            "elev": "no",
            "missing": "M",
            "trace": "T",
            "direct": "yes",
            "report_type": [3, 4],
        }
        request = Request(
            f"{IEM_URL}?{urlencode(params, doseq=True)}",
            headers={"User-Agent": "weather-market-lab/0.1"},
        )
        with urlopen(request, timeout=30) as response:
            raw = response.read()
        lines = raw.decode("utf-8-sig").splitlines()
        reader = csv.DictReader(lines)
        if (
            reader.fieldnames != ["station", "valid", "metar"]
            or next(reader, None) is None
        ):
            raise ValueError(f"IEM returned no usable EFHK rows for {year}")
        output.write_bytes(raw)
        if year < 2026:
            time.sleep(3)


if __name__ == "__main__":
    main()
