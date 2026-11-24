"""Evaluate additional wind and pressure features in the EFHK METAR nowcast."""

import argparse
import csv
import json
import re
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import numpy as np

from experiments.efhk_nowcast import (
    CLASS_NAMES,
    HORIZONS,
    features,
    label,
    load_iem,
    probabilities,
    read_report,
)

_WIND = re.compile(r"(\d{3}|VRB)(\d{2,3})(?:G\d{2,3})?KT")
_PRESSURE = re.compile(r"Q(\d{4})")
Weather = tuple[float, float, float, float]


def parse_weather(report: str) -> Weather | None:
    wind = pressure = None
    for token in report.partition(" RMK ")[0].split():
        if match := _WIND.fullmatch(token):
            wind = match.groups()
        if match := _PRESSURE.fullmatch(token):
            pressure = float(match[1])
    if wind is None or pressure is None:
        return None
    direction, speed_text = wind
    speed = float(speed_text)
    if direction == "VRB":
        return speed, 0.0, 0.0, pressure
    bearing = np.radians(int(direction))
    return (
        speed,
        float(speed * np.cos(bearing)),
        float(speed * np.sin(bearing)),
        pressure,
    )


def load_weather(folder: Path) -> dict[date, dict[int, Weather]]:
    weather: dict[date, dict[int, Weather]] = defaultdict(dict)
    for path in sorted(folder.glob("iem-*.csv")):
        with path.open(newline="", encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                if read_report(row["metar"]) is None:
                    continue
                stamp = datetime.fromisoformat(row["valid"])
                value = parse_weather(row["metar"])
                if value is not None:
                    weather[stamp.date()][stamp.hour * 60 + stamp.minute] = value
    return weather


def weather_features(day: dict[int, Weather], hour: int) -> np.ndarray:
    times = sorted(day)
    latest = max(t for t in times if t + 10 <= hour * 60)
    past = max(t for t in times if t + 10 <= (hour - 3) * 60)
    if latest != hour * 60 - 10 or past != (hour - 3) * 60 - 10:
        raise ValueError("Missing wind or QNH at the requested METAR timestamp")
    return np.array((*day[latest], day[latest][-1] - day[past][-1]))


def model_inputs(readings, weather, day, hour, extra):
    x = features(readings[day], hour)
    if not extra:
        return x
    return np.r_[x, weather_features(weather[day], hour)]


def compare(baseline, extended, archived_weather, test, test_weather, start: date):
    result = []
    for hour in HORIZONS:
        for name, archive, extra in (
            ("short_temperature", baseline, False),
            ("full_temperature", extended, False),
            ("full_weather", extended, True),
        ):
            train_days = []
            train_x = []
            for day in sorted(d for d in archive if d < start):
                try:
                    train_x.append(
                        model_inputs(archive, archived_weather, day, hour, extra)
                    )
                except (KeyError, ValueError):
                    continue
                train_days.append(day)
            train_y = np.array([label(archive[day], hour) for day in train_days])
            test_days = sorted(test)
            test_x = np.stack(
                [
                    model_inputs(test, test_weather, day, hour, extra)
                    for day in test_days
                ]
            )
            p = probabilities(np.stack(train_x), train_y, test_x)["logistic"]
            for day, forecast in zip(test_days, p, strict=True):
                result.append(
                    {
                        "date": day.isoformat(),
                        "hour": hour,
                        "model": name,
                        "training_days": len(train_days),
                        "actual_class": CLASS_NAMES[label(test[day], hour)],
                        "probabilities": forecast.tolist(),
                    }
                )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-dir", type=Path, required=True)
    parser.add_argument("--full-dir", type=Path, required=True)
    parser.add_argument("--test-dir", type=Path, required=True)
    parser.add_argument("--test-start", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    short = load_iem(args.baseline_dir)
    full = load_iem(args.full_dir)
    test = {d: r for d, r in load_iem(args.test_dir).items() if d >= args.test_start}
    rows = compare(
        short,
        full,
        load_weather(args.full_dir),
        test,
        load_weather(args.test_dir),
        args.test_start,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
