"""Command-line entry point for inspecting an AWC METAR snapshot."""

import argparse
import json
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path

from weather_market_lab.metar import resolve_snapshot


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Compute EFHK's maximum in an AWC snapshot."
    )
    parser.add_argument(
        "snapshot", type=Path, help="Local copy of an AWC format=raw response"
    )
    parser.add_argument(
        "--date", type=date.fromisoformat, required=True, help="Helsinki local date"
    )
    parser.add_argument(
        "--window-end",
        type=datetime.fromisoformat,
        required=True,
        help="AWC query date in ISO 8601 format with a UTC offset",
    )
    parser.add_argument(
        "--window-hours", type=int, default=30, help="AWC query lookback in hours"
    )
    args = parser.parse_args(argv)

    try:
        snapshot = args.snapshot.read_text(encoding="utf-8-sig")
        result = resolve_snapshot(
            snapshot,
            local_date=args.date,
            window_end=args.window_end,
            window_hours=args.window_hours,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    maximum = result.maximum
    evidence = None
    if maximum is not None:
        evidence = {
            "observed_at_utc": maximum.observed_at.isoformat(),
            "temperature_tenths_c": maximum.temperature_tenths_c,
            "temperature_source": maximum.temperature_source,
            "report": maximum.report,
        }

    print(
        json.dumps(
            {
                "station": "EFHK",
                "local_date": result.local_date.isoformat(),
                "status": "snapshot_maximum"
                if maximum
                else "no_qualifying_temperature",
                "routine_reports": result.routine_reports,
                "reports_with_temperature": result.reports_with_temperature,
                "rounded_maximum_c": result.rounded_maximum_c,
                "maximum": evidence,
            },
            indent=2,
        )
    )
