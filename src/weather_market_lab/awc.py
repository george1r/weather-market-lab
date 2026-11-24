"""Download and preserve raw EFHK observations from Aviation Weather Center."""

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

AWC_METAR_URL = "https://aviationweather.gov/api/data/metar"
RAW_FILENAME = "metar.txt"
METADATA_FILENAME = "metadata.json"


def capture_metar(
    archive_dir: Path, *, window_end: datetime, window_hours: int
) -> Path:
    """Save an AWC response and its provenance, then return the capture directory."""
    if window_end.utcoffset() is None:
        raise ValueError("window_end must include a UTC offset")
    window_end = window_end.astimezone(UTC)
    if window_end.microsecond:
        raise ValueError("AWC query times must use whole seconds")
    if not 0 < window_hours < 28 * 24:
        raise ValueError("window_hours must be positive and less than 28 days")

    window_start = window_end - timedelta(hours=window_hours)
    query_end = window_end.isoformat().replace("+00:00", "Z")
    query = urlencode(
        {"ids": "EFHK", "format": "raw", "date": query_end, "hours": window_hours}
    )
    url = f"{AWC_METAR_URL}?{query}"
    request = Request(
        url, headers={"Accept": "text/plain", "User-Agent": "weather-market-lab/0.1"}
    )
    try:
        with urlopen(request, timeout=20) as response:
            status: int = response.status
            if status not in (200, 204):
                raise OSError(f"unexpected HTTP status {status}")
            raw = response.read()
            retrieved_at = datetime.now(UTC)
    except (OSError, HTTPException) as exc:
        raise OSError(f"AWC download failed: {exc}") from exc

    metadata = {
        "source": "Aviation Weather Center",
        "station": "EFHK",
        "format": "raw",
        "request_url": url,
        "window_start_utc": window_start.isoformat(),
        "window_end_utc": window_end.isoformat(),
        "window_hours": window_hours,
        "retrieved_at_utc": retrieved_at.isoformat(),
        "http_status": status,
        "sha256": sha256(raw).hexdigest(),
    }

    archive_dir.mkdir(parents=True, exist_ok=True)
    capture_id = f"{retrieved_at:%Y%m%dT%H%M%S.%fZ}-{uuid4().hex[:8]}"
    destination = archive_dir / capture_id
    # Publish both files together after writing them on the same filesystem.
    with TemporaryDirectory(prefix=".staging-", dir=archive_dir) as work_dir:
        staging = Path(work_dir) / capture_id
        staging.mkdir()
        (staging / RAW_FILENAME).write_bytes(raw)
        (staging / METADATA_FILENAME).write_text(
            json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
        )
        staging.rename(destination)

    return destination
