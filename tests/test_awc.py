import json
from datetime import UTC, date, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request

import pytest

from weather_market_lab import awc
from weather_market_lab.cli import fetch_main
from weather_market_lab.metar import resolve_snapshot

WINDOW_END = datetime(2026, 11, 24, 1, tzinfo=UTC)
RESPONSE = b"METAR EFHK 230920Z 01/M01 Q1006\r\nEFHK 230950Z 00/M01 Q1006\r\n"


class AWCResponse(BytesIO):
    def __init__(self, content: bytes, status: int = 200) -> None:
        super().__init__(content)
        self.status = status


def test_fetch_archives_original_response_and_resolves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def open_awc(request: Request, *, timeout: int) -> AWCResponse:
        parts = urlsplit(request.full_url)
        assert parts.hostname == "aviationweather.gov"
        assert parts.path == "/api/data/metar"
        assert parse_qs(parts.query) == {
            "ids": ["EFHK"],
            "format": ["raw"],
            "date": ["2026-11-24T01:00:00Z"],
            "hours": ["30"],
        }
        assert request.get_header("User-agent") == "weather-market-lab/0.1"
        assert timeout > 0
        return AWCResponse(RESPONSE)

    monkeypatch.setattr(awc, "urlopen", open_awc)
    fetch_main(
        [
            "--date",
            "2026-11-23",
            "--window-end",
            "2026-11-24T03:00:00+02:00",
            "--output-dir",
            str(tmp_path),
        ]
    )

    output = json.loads(capsys.readouterr().out)
    raw = Path(output["capture"]["raw"])
    metadata = json.loads(Path(output["capture"]["metadata"]).read_text())
    assert raw.read_bytes() == RESPONSE
    assert metadata["sha256"] == sha256(RESPONSE).hexdigest()
    assert metadata["window_start_utc"] == "2026-11-22T19:00:00+00:00"
    assert metadata["window_end_utc"] == "2026-11-24T01:00:00+00:00"
    assert datetime.fromisoformat(metadata["retrieved_at_utc"]).tzinfo == UTC
    assert metadata["http_status"] == 200
    assert output["routine_reports"] == 2
    assert output["rounded_maximum_c"] == 1


def test_empty_response_is_archived_on_every_capture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def empty_response(request: Request, *, timeout: int) -> AWCResponse:
        return AWCResponse(b"", 204)

    monkeypatch.setattr(awc, "urlopen", empty_response)
    first = awc.capture_metar(tmp_path, window_end=WINDOW_END, window_hours=30)
    second = awc.capture_metar(tmp_path, window_end=WINDOW_END, window_hours=30)

    assert set(tmp_path.iterdir()) == {first, second}
    for path in (first, second):
        assert (path / awc.RAW_FILENAME).read_bytes() == b""
        metadata = json.loads((path / awc.METADATA_FILENAME).read_text())
        assert metadata["http_status"] == 204


def test_failed_download_leaves_no_capture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failed_response(request: Request, *, timeout: int) -> AWCResponse:
        raise URLError("unavailable")

    monkeypatch.setattr(awc, "urlopen", failed_response)
    with pytest.raises(OSError, match="AWC download failed"):
        awc.capture_metar(tmp_path, window_end=WINDOW_END, window_hours=30)

    assert list(tmp_path.iterdir()) == []


def test_parse_error_preserves_the_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    unexpected = b"unexpected response"
    monkeypatch.setattr(awc, "urlopen", lambda *args, **kwargs: AWCResponse(unexpected))

    with pytest.raises(SystemExit) as exc_info:
        fetch_main(
            [
                "--date",
                "2026-11-23",
                "--window-end",
                "2026-11-24T01:00:00Z",
                "--output-dir",
                str(tmp_path),
            ]
        )

    assert exc_info.value.code == 2
    [capture] = list(tmp_path.iterdir())
    assert (capture / awc.RAW_FILENAME).read_bytes() == unexpected
    assert str(capture) in capsys.readouterr().err


def test_replays_the_archived_november_23_market() -> None:
    fixture = Path(__file__).parent / "fixtures" / "efhk-2026-11-23"
    raw = (fixture / awc.RAW_FILENAME).read_bytes()
    metadata = json.loads((fixture / awc.METADATA_FILENAME).read_text())

    assert sha256(raw).hexdigest() == metadata["sha256"]
    result = resolve_snapshot(
        raw.decode("utf-8-sig"),
        local_date=date(2026, 11, 23),
        window_end=datetime.fromisoformat(metadata["window_end_utc"]),
        window_hours=metadata["window_hours"],
    )

    assert result.routine_reports == result.reports_with_temperature == 48
    assert result.maximum is not None
    assert result.maximum.observed_at == datetime(2026, 11, 23, 9, 20, tzinfo=UTC)
    assert result.rounded_maximum_c == 1
