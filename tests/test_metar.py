import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from weather_market_lab.cli import main
from weather_market_lab.metar import AmbiguousObservationError, resolve_snapshot

NOVEMBER_24 = date(2026, 11, 24)
NOVEMBER_WINDOW_END = datetime(2026, 11, 25, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    ("report", "tenths", "rounded", "source"),
    [
        ("18/12 Q1017 RMK T01390133", 139, 14, "remark"),
        ("17/12 Q1017 RMK T01740100", 174, 17, "remark"),
        ("17/12 Q1017 RMK T01650100", 165, 17, "remark"),
        ("M02/M03 Q1017 RMK T10171022", -17, -2, "remark"),
        ("M09/M10 Q1017 RMK T10851100", -85, -8, "remark"),
        ("M09/M10 Q1017 RMK T10861100", -86, -9, "remark"),
        ("00/M01 Q1017 RMK T10001012", 0, 0, "remark"),
        ("M00/M01 Q1017", 0, 0, "body"),
        ("M11/M17 Q1017 RMK 10139 401391055", -110, -11, "body"),
        ("04/01 Q1017 RMK T008000000 T0190 T21000100", 40, 4, "body"),
        ("04/01 T01390133 Q1017", 40, 4, "body"),
        ("02/ Q1017", 20, 2, "body"),
        ("02/// Q1017", 20, 2, "body"),
    ],
)
def test_temperature_selection(
    report: str, tenths: int, rounded: int, source: str
) -> None:
    result = resolve_snapshot(
        f"METAR EFHK 241020Z 35012KT 9999 BKN016 {report}=",
        local_date=NOVEMBER_24,
        window_end=NOVEMBER_WINDOW_END,
    )

    assert result.maximum is not None
    assert result.maximum.temperature_tenths_c == tenths
    assert result.maximum.temperature_source == source
    assert result.rounded_maximum_c == rounded


def test_filters_to_routine_station_local_day() -> None:
    raw = """
METAR EFHK 232159Z 17/11 Q1017
METAR EFHK 232200Z 03/01 Q1017
SPECI EFHK 241007Z 19/11 Q1017
METAR EFTP 241020Z 18/12 Q1017
EFHK 241050Z 04/01 Q1017
METAR EFHK 241120Z 03/01 Q1017 RMK T00340122
METAR EFHK 242159Z 02/01 Q1017
METAR EFHK 242200Z 16/09 Q1017
METAR EFHK 250020Z 15/09 Q1017
"""
    result = resolve_snapshot(
        raw, local_date=NOVEMBER_24, window_end=NOVEMBER_WINDOW_END
    )

    assert result.routine_reports == result.reports_with_temperature == 4
    assert result.maximum is not None
    assert result.maximum.observed_at == datetime(2026, 11, 24, 10, 50, tzinfo=UTC)
    assert result.rounded_maximum_c == 4


def test_summer_local_midnight_and_year_rollover() -> None:
    raw = """
EFHK 302059Z 22/10 Q1017
EFHK 302100Z 14/10 Q1017
EFHK 010020Z 12/10 Q1017
EFHK 012100Z 22/10 Q1017
"""
    result = resolve_snapshot(
        raw,
        local_date=date(2026, 7, 1),
        window_end=datetime(2026, 7, 2, 1, tzinfo=UTC),
    )
    assert result.routine_reports == 2
    assert result.maximum is not None
    assert result.maximum.observed_at == datetime(2026, 6, 30, 21, tzinfo=UTC)

    year_end = resolve_snapshot(
        "EFHK 312220Z 02/01 Q1017\nEFHK 010020Z 01/01 Q1017",
        local_date=date(2027, 1, 1),
        window_end=datetime(2027, 1, 2, 1, tzinfo=UTC),
    )
    assert year_end.routine_reports == 2
    assert year_end.maximum is not None
    assert year_end.maximum.observed_at == datetime(2026, 12, 31, 22, 20, tzinfo=UTC)


@pytest.mark.parametrize(
    ("day", "raw", "end", "maximum"),
    [
        (
            date(2026, 3, 29),
            "EFHK 282200Z 01/00 Q1017\n"
            "EFHK 292059Z 03/00 Q1017\n"
            "EFHK 292100Z 19/00 Q1017",
            datetime(2026, 3, 30, 0, tzinfo=UTC),
            datetime(2026, 3, 29, 20, 59, tzinfo=UTC),
        ),
        (
            date(2026, 10, 25),
            "EFHK 250030Z 03/00 Q1017\n"
            "EFHK 250130Z 04/00 Q1017\n"
            "EFHK 252200Z 19/00 Q1017",
            datetime(2026, 10, 26, 0, tzinfo=UTC),
            datetime(2026, 10, 25, 1, 30, tzinfo=UTC),
        ),
    ],
)
def test_daylight_saving_transition(
    day: date, raw: str, end: datetime, maximum: datetime
) -> None:
    result = resolve_snapshot(raw, local_date=day, window_end=end)
    assert result.routine_reports == 2
    assert result.maximum is not None
    assert result.maximum.observed_at == maximum


@pytest.mark.parametrize(
    "report",
    [
        "METAR COR EFHK 241020Z 01/M02 Q1017",
        "METAR EFHK 241020Z COR 01/M02 Q1017",
        "EFHK 241020Z 01/M02 Q1017",
    ],
)
def test_uses_the_version_shown_by_the_snapshot(report: str) -> None:
    result = resolve_snapshot(
        f"{report}\n  {report} =\n",
        local_date=NOVEMBER_24,
        window_end=NOVEMBER_WINDOW_END,
    )
    assert result.routine_reports == 1
    assert result.rounded_maximum_c == 1


@pytest.mark.parametrize("reverse", [False, True])
def test_conflicting_versions_require_source_evidence(reverse: bool) -> None:
    reports = ["METAR EFHK 241020Z 02/M02 Q1017", "METAR COR EFHK 241020Z 01/M02 Q1017"]
    if reverse:
        reports.reverse()

    with pytest.raises(AmbiguousObservationError, match="2026-11-24T10:20:00"):
        resolve_snapshot(
            "\n".join(reports),
            local_date=NOVEMBER_24,
            window_end=NOVEMBER_WINDOW_END,
        )


def test_disregards_missing_temperature() -> None:
    raw = "METAR EFHK 241020Z NIL\nEFHK 241050Z ///M02 Q1017"
    result = resolve_snapshot(
        raw, local_date=NOVEMBER_24, window_end=NOVEMBER_WINDOW_END
    )
    assert result.routine_reports == 2
    assert result.reports_with_temperature == 0
    assert result.maximum is None
    assert result.rounded_maximum_c is None


@pytest.mark.parametrize(
    "raw", ["EFHK 220020Z 05/01 Q1017", "EFHK 242460Z 05/01 Q1017"]
)
def test_inconsistent_observation_times_are_reported(raw: str) -> None:
    with pytest.raises(ValueError, match="line 1: invalid or out-of-window"):
        resolve_snapshot(raw, local_date=NOVEMBER_24, window_end=NOVEMBER_WINDOW_END)


def test_cli_returns_auditable_snapshot_maximum(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    snapshot = tmp_path / "efhk.txt"
    snapshot.write_text(
        "EFHK 241120Z 02/01 Q1017\nEFHK 241020Z 02/01 Q1017 RMK T00151002\n"
        "EFHK 240950Z 02/01 Q1017",
        encoding="utf-8-sig",
    )
    main(
        [str(snapshot), "--date", "2026-11-24", "--window-end", "2026-11-25T01:00:00Z"]
    )
    assert json.loads(capsys.readouterr().out) == {
        "station": "EFHK",
        "local_date": "2026-11-24",
        "status": "snapshot_maximum",
        "routine_reports": 3,
        "reports_with_temperature": 3,
        "rounded_maximum_c": 2,
        "maximum": {
            "observed_at_utc": "2026-11-24T09:50:00+00:00",
            "temperature_tenths_c": 20,
            "temperature_source": "body",
            "report": "EFHK 240950Z 02/01 Q1017",
        },
    }
