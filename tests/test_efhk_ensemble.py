import importlib

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("sklearn")
ensemble = importlib.import_module("experiments.efhk_meps_ensemble")
weather = importlib.import_module("experiments.efhk_metar_weather")


def test_update_assigns_every_lower_member_to_the_known_maximum() -> None:
    bands = [(-np.inf, 7), (8, 8), (9, np.inf)]
    original = ensemble.members_to_probabilities([7, 7.2, 8.3, 9.0, 9.2], bands, 0)
    updated = ensemble.add_observed_maximum(original, bands, 8)

    assert original == pytest.approx([0.4, 0.2, 0.4])
    assert updated == pytest.approx([0, 0.6, 0.4])


def test_weather_parser_keeps_sustained_speed_and_qnh() -> None:
    observation = weather.parse_weather(
        "EFHK 010550Z 09012G22KT 9999 SCT030 05/02 Q1013"
    )
    assert observation == pytest.approx((12, 0, 12, 1013))
