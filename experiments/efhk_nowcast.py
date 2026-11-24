"""Chronological evaluation of a probabilistic METAR nowcast for EFHK."""

import argparse
import csv
import json
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from weather_market_lab.metar import _HEADER, HELSINKI, _observation_time, _temperature

HORIZONS = (6, 12, 18)
REPORT_MINUTES = tuple(range(20, 24 * 60, 30))
FEATURE_NAMES = ("last_c", "max_so_far_c", "range_c", "change_3h_c")
CLASS_NAMES = ("0", "1", "2", "3+")
Day = dict[int, int]


def read_report(raw: str):
    line = " ".join(raw.strip().removesuffix("=").split())
    if not line or line.split(maxsplit=1)[0] == "SPECI":
        return None
    header = _HEADER.fullmatch(line)
    if header is None or header["station"] != "EFHK":
        raise ValueError(f"Expected an EFHK report: {line}")
    tenths, _ = _temperature(header["report"] or "")
    return header, tenths


def load_iem(folder: Path) -> dict[date, Day]:
    paths = sorted(folder.glob("iem-*.csv"))
    if not paths:
        raise ValueError(f"No iem-*.csv files found in {folder}")
    days: dict[date, Day] = defaultdict(dict)
    for path in paths:
        with path.open(newline="", encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                parsed = read_report(row["metar"])
                if parsed is None:
                    continue
                header, tenths = parsed
                stamp = datetime.fromisoformat(row["valid"]).replace(tzinfo=HELSINKI)
                reported_time = header["day"] + header["hour"] + header["minute"]
                if stamp.astimezone(UTC).strftime("%d%H%M") != reported_time:
                    raise ValueError(f"{path}: report timestamp disagrees with {stamp}")
                if tenths is not None:
                    minute = stamp.hour * 60 + stamp.minute
                    previous = days[stamp.date()].setdefault(minute, tenths)
                    if previous != tenths:
                        raise ValueError(f"{path}: conflicting temperatures at {stamp}")
    return keep_complete_days(days)


def keep_complete_days(days: dict[date, Day]) -> dict[date, Day]:
    slots = set(REPORT_MINUTES)
    return {day: readings for day, readings in days.items() if slots <= readings.keys()}


def load_pilot(path: Path) -> dict[date, Day]:
    metadata = json.loads(path.with_name("metadata.json").read_text(encoding="utf-8"))
    window_end = datetime.fromisoformat(metadata["window_end_utc"])
    window_start = window_end - timedelta(hours=metadata["window_hours"])
    days: dict[date, Day] = defaultdict(dict)
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        parsed = read_report(line)
        if parsed is None:
            continue
        header, tenths = parsed
        if tenths is not None:
            stamp = _observation_time(header, window_start, window_end).astimezone(
                HELSINKI
            )
            minute = stamp.hour * 60 + stamp.minute
            previous = days[stamp.date()].setdefault(minute, tenths)
            if previous != tenths:
                raise ValueError(f"{path}: conflicting temperatures at {stamp}")
    return keep_complete_days(days)


def rounded(tenths: int) -> int:
    return (tenths + 5) // 10


def available_values(readings: Day, hour: int) -> list[int]:
    # IEM has observation time. Allow a fixed ten minutes for publication.
    return [
        value for minute, value in sorted(readings.items()) if minute + 10 <= hour * 60
    ]


def features(readings: Day, hour: int) -> np.ndarray:
    available = available_values(readings, hour)
    latest, high, low = available[-1], max(available), min(available)
    three_hours_earlier = available_values(readings, hour - 3)[-1]
    return np.array([latest, high, high - low, latest - three_hours_earlier]) / 10


def label(readings: Day, hour: int) -> int:
    maximum = max(readings.values())
    seen_maximum = max(available_values(readings, hour))
    return min(rounded(maximum) - rounded(seen_maximum), len(CLASS_NAMES) - 1)


def probabilities(train_x, train_y, test_x) -> dict[str, np.ndarray]:
    base = np.bincount(train_y, minlength=len(CLASS_NAMES)) + 1
    climatology = np.tile(base / base.sum(), (len(test_x), 1))
    analogues = []
    for row in test_x:
        distance = np.abs(train_x[:, :2] - row[:2]).sum(axis=1)
        k = min(30, len(distance))
        edge = np.partition(distance, k - 1)[k - 1]
        neighbours = train_y[(distance < edge) | np.isclose(distance, edge)]
        counts = np.bincount(neighbours, minlength=len(CLASS_NAMES)) + 1
        analogues.append(counts / counts.sum())

    model = make_pipeline(StandardScaler(), LogisticRegression(C=1, max_iter=500))
    model.fit(train_x, train_y)
    logistic = np.zeros_like(climatology)
    logistic[:, model.classes_] = model.predict_proba(test_x)
    # Reserve a small training-derived probability for classes absent in the fold.
    logistic = (len(train_y) * logistic + 1) / (len(train_y) + len(CLASS_NAMES))
    return {
        "climatology": climatology,
        "analogues": np.stack(analogues),
        "logistic": logistic,
    }


def matrix(days: dict[date, Day], dates: list[date], hour: int):
    return (
        np.stack([features(days[day], hour) for day in dates]),
        np.array([label(days[day], hour) for day in dates]),
    )


def evaluate(days: dict[date, Day], first_test_year: int) -> list[dict]:
    scored = []
    for year in sorted({day.year for day in days if day.year >= first_test_year}):
        train = sorted(day for day in days if day.year < year)
        test = sorted(day for day in days if day.year == year)
        if not train:
            raise ValueError(f"No earlier training dates for {year}")
        for hour in HORIZONS:
            train_x, train_y = matrix(days, train, hour)
            test_x, test_y = matrix(days, test, hour)
            one_hot = np.eye(len(CLASS_NAMES))[test_y]
            for name, predicted in probabilities(train_x, train_y, test_x).items():
                losses = -np.log(predicted[np.arange(len(test)), test_y])
                brier = ((predicted - one_hot) ** 2).sum(axis=1)
                for day, actual, forecast, loss, score in zip(
                    test, test_y, predicted, losses, brier, strict=True
                ):
                    scored.append(
                        {
                            "date": day.isoformat(),
                            "hour": hour,
                            "model": name,
                            "actual_increment_class": CLASS_NAMES[actual],
                            "probabilities": forecast.tolist(),
                            "log_loss": float(loss),
                            "brier": float(score),
                        }
                    )
    if not scored:
        raise ValueError("No dates available for held-out evaluation")
    return scored


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iem-dir", type=Path, required=True)
    parser.add_argument("--first-test-year", type=int, default=2023)
    parser.add_argument("--pilot-snapshot", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    days = load_iem(args.iem_dir)
    result = {
        "complete_iem_days": len(days),
        "features": FEATURE_NAMES,
        "increment_c_classes": CLASS_NAMES,
        "scores": evaluate(days, args.first_test_year),
        "pilot": [],
    }
    if args.pilot_snapshot:
        pilot_days = load_pilot(args.pilot_snapshot)
        if not pilot_days:
            raise ValueError("The AWC snapshot contains no complete local day")
        for day, readings in sorted(pilot_days.items()):
            train = sorted(d for d in days if d < day)
            if not train:
                raise ValueError(f"No training dates earlier than {day}")
            for hour in HORIZONS:
                train_x, train_y = matrix(days, train, hour)
                view = features(readings, hour)
                estimates = probabilities(train_x, train_y, view[None, :])
                result["pilot"].append(
                    {
                        "date": day.isoformat(),
                        "hour": hour,
                        "known_max_c": rounded(max(available_values(readings, hour))),
                        "actual_increment_class": CLASS_NAMES[label(readings, hour)],
                        "training_days": len(train),
                        "probabilities": {
                            name: p[0].tolist() for name, p in estimates.items()
                        },
                    }
                )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
