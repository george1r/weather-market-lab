"""Regression tests for the experiment's as-of join and physical lower bound."""

import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.download_fmi_efhk import STATIONS  # noqa: E402
from experiments.download_meps_efhk import forecast_members  # noqa: E402
from experiments.efhk_fmi_features import features_at  # noqa: E402
from experiments.efhk_meps_fmi import Case, bucket_probability, predictions  # noqa: E402


def test_fmi_uses_only_readings_at_or_before_delayed_cutoff():
    cutoff = datetime(2026, 11, 23, 4, tzinfo=UTC)
    latest = cutoff - timedelta(minutes=20)
    readings = {
        (station, latest - timedelta(hours=hours)): float(index - hours)
        for index, station in enumerate(STATIONS)
        for hours in (0, 1, 3)
    }
    readings[(STATIONS[0], cutoff - timedelta(minutes=10))] = 50.0
    assert features_at(readings, cutoff, 20) == (1, 3, 1, 2, 3, 1, 3)
    assert features_at(readings, cutoff, 30) is None


def test_distribution_clips_to_observed_maximum_across_tail_buckets():
    lo = np.array([-np.inf, -1, 0, 1, 2])
    hi = np.array([-2, -1, 0, 1, np.inf])
    p = bucket_probability(lo, hi, 0, 0.5, 1.0)
    assert p[:2].tolist() == [0, 0]
    assert p[2] == pytest.approx(0.5)
    assert p.sum() == pytest.approx(1.0)
    p = bucket_probability(lo, hi, -3, -10.0, 1.0)
    assert p[-1] > 0.0
    assert p.sum() == pytest.approx(1.0)


def test_same_day_is_excluded_from_calibration():
    row = Case(date(2026, 11, 23), 6, 0, 1, np.zeros(5), ())
    with pytest.raises(ValueError, match="strictly before"):
        predictions([row], [row], {})


def test_post_cutoff_archive_timestamp_only_allowed_for_training(tmp_path):
    day = date(2025, 11, 23)
    forecast_entries = "".join(
        f'<dataset name="meps_mbr{i:03d}_sfc_20251122T12Z.ncml">'
        '<date type="modified">2026-03-18T14:17:52Z</date></dataset>'
        for i in range(5)
    )
    catalog = tmp_path / "catalog.xml"
    catalog.write_text(
        '<catalog xmlns="http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0">'
        f"{forecast_entries}</catalog>",
        encoding="utf-8",
    )
    assert len(forecast_members(catalog, day, historical_training=True)) == 5
    with pytest.raises(ValueError, match="outside the forecast window"):
        forecast_members(catalog, day, historical_training=False)
