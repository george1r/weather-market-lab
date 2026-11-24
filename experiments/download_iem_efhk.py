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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--full-season",
        action="store_true",
        help="Download November–December 2020–2025",
    )
    mode.add_argument(
        "--test-november", action="store_true", help="Download November 1–23, 2026"
    )
    args = parser.parse_args()
    folder = args.output_dir
    folder.mkdir(parents=True, exist_ok=True)
    if args.full_season:
        windows = [(y, 1, y + 1, 1, 1, "-nov-dec") for y in range(2020, 2026)]
    elif args.test_november:
        windows = [(2026, 1, 2026, 11, 24, "-test")]
    else:
        windows = [(y, 7, y, 12, 9, "") for y in range(2020, 2026)]
        windows.append((2026, 7, 2026, 11, 23, ""))
    for year, start_day, end_year, end_month, end_day, suffix in windows:
        output = folder / f"iem-{year}{suffix}.csv"
        if output.exists():
            continue
        params = {
            "station": "EFHK",
            "network": "FI__ASOS",
            "data": "metar",
            "year1": year,
            "month1": 11,
            "day1": start_day,
            "year2": end_year,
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
        if year != windows[-1][0]:
            time.sleep(3)


if __name__ == "__main__":
    main()
