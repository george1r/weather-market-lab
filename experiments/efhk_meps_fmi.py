"""Chronological ablation of MEPS ensemble calibration and FMI features."""

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import ndtr

from experiments.download_meps_efhk import forecast_members
from experiments.efhk_fmi_features import FMI_FEATURES, features_at, load_temperatures
from experiments.efhk_meps_ensemble import (
    add_observed_maximum,
    bounds,
    member_temperatures,
    members_to_probabilities,
    score,
)
from experiments.efhk_nowcast import (
    HELSINKI,
    HORIZONS,
    available_values,
    load_iem,
    load_pilot,
    rounded,
)

MIN_TRAIN_DAYS = 12
FMI_L2 = 8.0
BASELINE_ALPHA = 0.1


@dataclass(frozen=True)
class Case:
    day: date
    hour: int
    known: int
    actual: int
    members: np.ndarray
    fmi: tuple[float, ...]

    def as_record(self) -> dict:
        return {
            "date": self.day.isoformat(),
            "hour": self.hour,
            "known_max_c": self.known,
            "actual_max_c": self.actual,
            "member_maxima_c": self.members.tolist(),
            "fmi_features": list(self.fmi),
        }


def collect(meps_dir, days, fmi, delay, *, historical_training):
    rows = []
    skipped = {}
    for day, reports in sorted(days.items()):
        folder = meps_dir / day.isoformat()
        if len(list(folder.glob("meps_mbr*.ncml.txt"))) != 5:
            skipped[day.isoformat()] = "incomplete MEPS cycle"
            continue
        members = forecast_members(
            folder / "catalog.xml", day, historical_training=historical_training
        )
        trajectories = np.stack(
            [
                member_temperatures(folder / (member.attrib["name"] + ".txt"), day)
                for member in members
            ]
        )
        for hour in HORIZONS:
            cutoff = datetime.combine(day, time(hour), HELSINKI)
            local_features = features_at(fmi, cutoff, delay)
            if local_features is None:
                skipped[f"{day}/{hour:02d}"] = "incomplete FMI temperature history"
                continue
            rows.append(
                Case(
                    day,
                    hour,
                    rounded(max(available_values(reports, hour))),
                    rounded(max(reports.values())),
                    trajectories[:, hour:].max(axis=1),
                    local_features,
                )
            )
    return rows, skipped


def bucket_probability(lo, hi, known, center, sigma):
    # For Y = max(known, round(X)), the known-temperature bucket also contains
    # every realization of X below the known maximum.
    lower = np.where(np.asarray(lo) > known, np.asarray(lo) - 0.5, -np.inf)
    upper = np.asarray(hi) + 0.5
    z_high = (upper - center) / sigma
    z_low = (lower - center) / sigma
    p = np.where(z_low > 0, ndtr(-z_low) - ndtr(-z_high), ndtr(z_high) - ndtr(z_low))
    return np.where(np.asarray(hi) < known, 0.0, p)


@dataclass(frozen=True)
class Calibration:
    bias: float
    noise: float
    coefficients: np.ndarray
    fmi_mean: np.ndarray
    fmi_scale: np.ndarray

    def predict(self, case: Case, bands: list[tuple[float, float]]) -> np.ndarray:
        lo, hi = np.asarray(bands).T
        local = np.asarray(case.fmi)[: len(self.coefficients)] - self.fmi_mean
        shift = self.bias + (local / self.fmi_scale) @ self.coefficients
        center = np.median(case.members) + shift
        sigma = np.hypot(case.members.std(), self.noise)
        return bucket_probability(lo, hi, case.known, center, sigma)


def fit(cases: list[Case], *, with_fmi: bool) -> Calibration:
    ensemble = np.stack([case.members for case in cases])
    centers = np.median(ensemble, axis=1)
    spread = ensemble.std(axis=1)
    known = np.array([case.known for case in cases])
    actual = np.array([case.actual for case in cases])
    features = np.array([case.fmi if with_fmi else () for case in cases])
    mean = features.mean(axis=0)
    scale = features.std(axis=0)
    scale[scale < 1e-6] = 1.0
    x = (features - mean) / scale

    def objective(parameters):
        bias, noise = parameters[:2]
        coefficients = parameters[2:]
        p = bucket_probability(
            actual,
            actual,
            known,
            centers + bias + x @ coefficients,
            np.hypot(spread, noise),
        )
        return -np.log(np.maximum(p, 1e-15)).sum() + FMI_L2 * (
            coefficients @ coefficients
        )

    result = minimize(
        objective,
        [0.0, 1.0, *np.zeros(x.shape[1])],
        method="L-BFGS-B",
        bounds=[(-10.0, 10.0), (0.15, 10.0)] + [(None, None)] * x.shape[1],
    )
    if not result.success:
        raise RuntimeError(f"Ensemble calibration failed: {result.message}")
    return Calibration(*result.x[:2], result.x[2:], mean, scale)


def archive_contracts(replay):
    contracts = defaultdict(list)
    for row in replay["outcomes"]:
        contracts[(date.fromisoformat(row["date"]), row["hour"])].append(row)
    for trades in contracts.values():
        trades.sort(key=lambda row: bounds(row["outcome"])[0])
    return contracts


def predictions(cases: list[Case], training: list[Case], replay: dict) -> list[dict]:
    if (
        not cases
        or not training
        or max(r.day for r in training) >= min(r.day for r in cases)
    ):
        raise ValueError(
            "Calibration requires training dates strictly before test dates"
        )
    contracts = archive_contracts(replay)
    models = {}
    for hour in HORIZONS:
        rows = [r for r in training if r.hour == hour]
        if len(rows) < MIN_TRAIN_DAYS:
            raise ValueError(
                f"{hour:02d}:00 has only {len(rows)} matched training days"
            )
        models[hour] = fit(rows, with_fmi=False), fit(rows, with_fmi=True)
    results = []
    for case in cases:
        market = contracts[(case.day, case.hour)]
        names = [row["outcome"] for row in market]
        bands = [bounds(name) for name in names]
        if (
            not bands
            or bands[0][0] != -np.inf
            or bands[-1][1] != np.inf
            or any(left[1] + 1 != right[0] for left, right in zip(bands, bands[1:]))
        ):
            raise ValueError(f"{case.day}: expected an exhaustive market partition")
        (winner,) = [i for i, row in enumerate(market) if row["won"]]
        if not bands[winner][0] <= case.actual <= bands[winner][1]:
            raise ValueError(f"{case.day}: METAR maximum disagrees with the market")
        market_probs = np.array([row["market"] for row in market], dtype=float)
        calibrated, local = models[case.hour]
        variants = {
            "meps_metar": add_observed_maximum(
                members_to_probabilities(case.members, bands, BASELINE_ALPHA),
                bands,
                case.known,
            ),
            "calibrated": calibrated.predict(case, bands),
            "calibrated_fmi": local.predict(case, bands),
            "market": market_probs / market_probs.sum(),
        }
        for probabilities in variants.values():
            if np.any(probabilities < 0) or not np.isclose(probabilities.sum(), 1):
                raise ValueError(f"{case.day}: invalid probability distribution")
        results.append(
            {
                **case.as_record(),
                "contracts": names,
                "winner": names[winner],
                "probabilities": {name: p.tolist() for name, p in variants.items()},
                "scores": {name: score(p, winner) for name, p in variants.items()},
            }
        )
    return results


def summarize(rows: list[dict]) -> dict:
    by_horizon = {"all": rows}
    by_horizon.update({str(h): [r for r in rows if r["hour"] == h] for h in HORIZONS})
    return {
        label: {
            name: {
                metric: float(np.mean([r["scores"][name][metric] for r in cases]))
                for metric in ("log_loss", "brier")
            }
            for name in cases[0]["scores"]
        }
        for label, cases in by_horizon.items()
        if cases
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-meps", type=Path, required=True)
    parser.add_argument("--test-meps", type=Path, required=True)
    parser.add_argument(
        "--test-dates", nargs="+", type=date.fromisoformat, required=True
    )
    parser.add_argument("--iem", type=Path, required=True)
    parser.add_argument("--awc", type=Path, required=True)
    parser.add_argument("--fmi", type=Path, required=True)
    parser.add_argument("--market-replay", type=Path, required=True)
    parser.add_argument("--fmi-delay-minutes", type=int, default=20)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    test_dates = sorted(set(args.test_dates))
    historical = {d: r for d, r in load_iem(args.iem).items() if d < test_dates[0]}
    requested_train_days = {
        date.fromisoformat(p.name) for p in args.train_meps.iterdir() if p.is_dir()
    }
    train_days = {d: r for d, r in historical.items() if d in requested_train_days}
    awc_days = {}
    for day in test_dates:
        path = args.awc / f"awc-{day.day}" / "metar.txt"
        if path.is_file() and day in (reports := load_pilot(path)):
            awc_days[day] = reports[day]
    fmi = load_temperatures(args.fmi)
    train, train_skipped = collect(
        args.train_meps,
        train_days,
        fmi,
        args.fmi_delay_minutes,
        historical_training=True,
    )
    test, test_skipped = collect(
        args.test_meps,
        awc_days,
        fmi,
        args.fmi_delay_minutes,
        historical_training=False,
    )
    if not test:
        raise ValueError("No matching complete test cases")
    replay = json.loads(args.market_replay.read_text(encoding="utf-8"))
    results = predictions(test, train, replay)
    output = {
        "fmi_features": FMI_FEATURES,
        "fmi_delay_minutes_assumed": args.fmi_delay_minutes,
        "metar_delay_minutes_assumed": 10,
        "training_dates_by_hour": {
            h: [r.day.isoformat() for r in train if r.hour == h] for h in HORIZONS
        },
        "training_rows": [case.as_record() for case in train],
        "test_dates_requested": [d.isoformat() for d in test_dates],
        "training_skipped": {
            **{
                d.isoformat(): "missing complete IEM day"
                for d in sorted(requested_train_days - historical.keys())
            },
            **train_skipped,
        },
        "test_skipped": {
            **{
                d.isoformat(): "missing complete AWC day"
                for d in test_dates
                if d not in awc_days
            },
            **test_skipped,
        },
        "scores": summarize(results),
        "rows": results,
    }
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
