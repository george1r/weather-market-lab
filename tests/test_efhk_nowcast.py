import importlib

import pytest

pytest.importorskip("sklearn")
nowcast = importlib.import_module("experiments.efhk_nowcast")


def test_future_report_changes_label_without_changing_noon_features() -> None:
    readings = dict.fromkeys(nowcast.REPORT_MINUTES, 5)
    future_warming = readings | {12 * 60 + 20: 25}

    assert (
        nowcast.features(readings, 12).tolist()
        == nowcast.features(future_warming, 12).tolist()
    )
    assert nowcast.label(readings, 12) == 0
    assert nowcast.label(future_warming, 12) == 2


def test_pilot_report_exactly_at_cutoff_waits_for_publication() -> None:
    readings = dict.fromkeys(nowcast.REPORT_MINUTES, 0)
    readings[11 * 60 + 50] = 10
    readings[12 * 60] = 20

    assert nowcast.features(readings, 12)[0] == 1
    assert nowcast.label(readings, 12) == 1
