"""Compare the five-member MEPS forecast with its METAR maximum update."""

import argparse
import json
import re
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import numpy as np

from experiments.efhk_nowcast import (
    HELSINKI,
    available_values,
    load_pilot,
    rounded,
)

_TEMPERATURES = re.compile(r"^\[\d+\]\[0\]\[0\], ([\d.]+)$", re.M)


def member_temperatures(path: Path, day: date) -> np.ndarray:
    raw = path.read_text(encoding="utf-8")
    run = re.search(r"^forecast_reference_time, (\S+)$", raw, re.M)
    valid = re.search(r"^time\[24\]\n([^\n]+)", raw, re.M)
    latitude = re.search(r"^latitude\[1\]\[1\]\n\[0\], (\S+)", raw, re.M)
    longitude = re.search(r"^longitude\[1\]\[1\]\n\[0\], (\S+)", raw, re.M)
    if not (run and valid and latitude and longitude):
        raise ValueError(f"{path}: missing forecast metadata")
    init = datetime.combine(day - timedelta(days=1), time(12), tzinfo=UTC)
    if datetime.fromtimestamp(float(run[1]), UTC) != init:
        raise ValueError(f"{path}: unexpected forecast initialization")
    times = [datetime.fromtimestamp(float(s), HELSINKI) for s in valid[1].split(",")]
    if times != [datetime.combine(day, time(h), tzinfo=HELSINKI) for h in range(24)]:
        raise ValueError(f"{path}: unexpected hourly forecast validity times")
    if (
        abs(float(latitude[1]) - 60.30985) > 0.0001
        or abs(float(longitude[1]) - 24.96627) > 0.0001
    ):
        raise ValueError(f"{path}: unexpected EFHK grid cell")
    temperatures = np.array(_TEMPERATURES.findall(raw), dtype=float) - 273.15
    if temperatures.shape != (24,) or np.any(abs(temperatures) >= 50):
        raise ValueError(f"{path}: unusable temperature trajectory")
    return temperatures


def bounds(name: str) -> tuple[float, float]:
    match = re.fullmatch(r"(-?\d+)°C(?: (or below|or higher))?", name)
    if match is None:
        raise ValueError(f"Unrecognized contract temperature: {name}")
    value = int(match[1])
    if match[2] == "or below":
        return -np.inf, value
    if match[2] == "or higher":
        return value, np.inf
    return value, value


def members_to_probabilities(maxima, bands, alpha) -> np.ndarray:
    values = np.floor(np.asarray(maxima) + 0.5)
    counts = np.array([((lo <= values) & (values <= hi)).sum() for lo, hi in bands])
    if counts.sum() != len(values):
        raise ValueError("Temperature bands must partition all ensemble outcomes")
    weighted = counts + alpha
    return weighted / weighted.sum()


def add_observed_maximum(probabilities, bands, known) -> np.ndarray:
    indices = [i for i, (low, high) in enumerate(bands) if low <= known <= high]
    if len(indices) != 1:
        raise ValueError("Measured maximum must be in exactly one contract band")
    index = indices[0]
    updated = probabilities.copy()
    updated[index] += updated[:index].sum()
    updated[:index] = 0
    return updated


def score(probabilities, won: int) -> dict[str, float]:
    target = np.eye(len(probabilities))[won]
    return {
        "log_loss": float(-np.log(max(probabilities[won], 1e-6))),
        "brier": float(np.square(probabilities - target).sum()),
        "winner_probability": float(probabilities[won]),
    }


def evaluate(archive: Path, metar: Path, replay: dict, days: list[date]) -> dict:
    by_day = {d.isoformat(): [] for d in days}
    for record in replay["outcomes"]:
        if record["date"] in by_day:
            by_day[record["date"]].append(record)
    rows = []
    for day in days:
        files = sorted((archive / day.isoformat()).glob("meps_mbr*.ncml.txt"))
        if len(files) != 5:
            raise ValueError(f"{day}: expected five complete member forecasts")
        members = np.stack([member_temperatures(path, day) for path in files])
        metar_file = metar / f"awc-{day.day}" / "metar.txt"
        observed = load_pilot(metar_file)[day]
        for hour in (6, 12, 18):
            contracts = [o for o in by_day[day.isoformat()] if o["hour"] == hour]
            contracts.sort(key=lambda c: bounds(c["outcome"])[0])
            bands = [bounds(o["outcome"]) for o in contracts]
            if (
                not bands
                or bands[0][0] != -np.inf
                or bands[-1][1] != np.inf
                or any(left[1] + 1 != right[0] for left, right in zip(bands, bands[1:]))
            ):
                raise ValueError(
                    f"{day}: market contracts do not form a complete partition"
                )
            (winner,) = [i for i, o in enumerate(contracts) if o["won"]]
            known = rounded(max(available_values(observed, hour)))
            actual = rounded(max(observed.values()))
            if not bands[winner][0] <= actual <= bands[winner][1]:
                raise ValueError(f"{day}: observed maximum disagrees with resolution")
            market = np.array([o["market"] for o in contracts])
            market /= market.sum()
            future = members[:, hour:].max(axis=1)
            daily = members.max(axis=1)
            distributions = {"market": market}
            for alpha in (0.0, 0.1, 0.25, 0.5):
                distributions[f"meps@{alpha}"] = members_to_probabilities(
                    daily, bands, alpha
                )
                future_p = members_to_probabilities(future, bands, alpha)
                distributions[f"meps_metar@{alpha}"] = add_observed_maximum(
                    future_p, bands, known
                )
            rows.append(
                {
                    "date": day.isoformat(),
                    "hour": hour,
                    "winner": contracts[winner]["outcome"],
                    "contracts": [o["outcome"] for o in contracts],
                    "known_max_c": known,
                    "meps_daily_member_maxima_c": daily.tolist(),
                    "meps_remaining_member_maxima_c": future.tolist(),
                    "meps_remaining_mean_c": float(future.mean()),
                    "meps_remaining_spread_c": float(future.std()),
                    "probabilities": {
                        name: p.tolist() for name, p in distributions.items()
                    },
                    "scores": {
                        name: score(p, winner) for name, p in distributions.items()
                    },
                }
            )
    return {"members_per_day": 5, "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--metar", type=Path, required=True)
    parser.add_argument("--market-replay", type=Path, required=True)
    parser.add_argument("--dates", nargs="+", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    replay = json.loads(args.market_replay.read_text(encoding="utf-8"))
    output = evaluate(args.archive, args.metar, replay, sorted(set(args.dates)))
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
