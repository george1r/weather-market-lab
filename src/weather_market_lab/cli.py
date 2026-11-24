"""Command-line entry points for capturing and inspecting AWC snapshots."""

import argparse
import json
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path

from weather_market_lab.awc import METADATA_FILENAME, RAW_FILENAME, capture_metar
from weather_market_lab.metar import SnapshotMaximum, resolve_snapshot


def _add_query_arguments(parser: argparse.ArgumentParser) -> None:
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


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Compute EFHK's maximum in an AWC snapshot."
    )
    parser.add_argument(
        "snapshot", type=Path, help="Local copy of an AWC format=raw response"
    )
    _add_query_arguments(parser)
    args = parser.parse_args(argv)
    try:
        result = resolve_snapshot(
            args.snapshot.read_text(encoding="utf-8-sig"),
            local_date=args.date,
            window_end=args.window_end,
            window_hours=args.window_hours,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    _print_result(result)


def fetch_main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Archive an AWC snapshot and compute EFHK's local-day maximum."
    )
    _add_query_arguments(parser)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/awc/efhk"),
        help="Destination for timestamped captures (default: data/awc/efhk)",
    )
    args = parser.parse_args(argv)
    try:
        capture_dir = capture_metar(
            args.output_dir, window_end=args.window_end, window_hours=args.window_hours
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    raw_path = capture_dir / RAW_FILENAME
    try:
        result = resolve_snapshot(
            raw_path.read_text(encoding="utf-8-sig"),
            local_date=args.date,
            window_end=args.window_end,
            window_hours=args.window_hours,
        )
    except (OSError, ValueError) as exc:
        parser.error(f"{exc} (snapshot archived at {capture_dir})")

    _print_result(result, capture_dir=capture_dir)


def _print_result(result: SnapshotMaximum, *, capture_dir: Path | None = None) -> None:
    maximum = result.maximum
    evidence = None
    if maximum is not None:
        evidence = {
            "observed_at_utc": maximum.observed_at.isoformat(),
            "temperature_tenths_c": maximum.temperature_tenths_c,
            "temperature_source": maximum.temperature_source,
            "report": maximum.report,
        }

    output: dict[str, object] = {
        "station": "EFHK",
        "local_date": result.local_date.isoformat(),
        "status": "snapshot_maximum" if maximum else "no_qualifying_temperature",
        "routine_reports": result.routine_reports,
        "reports_with_temperature": result.reports_with_temperature,
        "rounded_maximum_c": result.rounded_maximum_c,
        "maximum": evidence,
    }
    if capture_dir is not None:
        output["capture"] = {
            "raw": str(capture_dir / RAW_FILENAME),
            "metadata": str(capture_dir / METADATA_FILENAME),
        }
    print(json.dumps(output, indent=2))
