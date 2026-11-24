# Weather Market Lab

Hyperlocal probabilistic weather forecasting and quantitative pricing of weather
prediction markets. The initial research site is Helsinki-Vantaa Airport (EFHK).

The target is the maximum reported by eligible routine airport observations on
the station's local date, under the rules of the specific Polymarket event. We
test whether station-specific forecast corrections improve outcome probabilities
relative to contemporaneous market prices. Trading profitability remains an
open empirical question.

[Research roadmap](ROADMAP.md) · [EFHK resolution rules](docs/efhk-resolution.md)

## Run the EFHK resolution engine

With Python 3.11 or later:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest
ruff check .
mypy
```

Download and archive an AWC response by passing the UTC query end and lookback
from the market's rules. The example uses the November 23, 2026 market and can
be downloaded while the query remains within AWC's archive coverage.

```bash
weather-market-fetch --date 2026-11-23 \
  --window-end 2026-11-24T01:00:00Z --window-hours 30
```

By default each download gets its own directory under `data/awc/efhk/`.
It contains the original `metar.txt` and a `metadata.json` with the request
URL, UTC bounds, retrieval time, HTTP status and SHA-256 digest.
Set `--output-dir` to choose another archive location.

To reproduce the November 23 calculation without a network request:

```bash
weather-market-resolve tests/fixtures/efhk-2026-11-23/metar.txt \
  --date 2026-11-23 --window-end 2026-11-24T01:00:00Z --window-hours 30
```

The JSON contains the highest eligible reading in tenths of a degree, the
rounded Celsius value, counts, and the report that supplied the maximum.
It describes the supplied snapshot. A missing maximum remains unknown.
The [November 23 comparison](docs/efhk-resolution.md#november-23-replay)
records the first match against a closed market. Reconstructing the exact
settlement-time snapshot and using the fallback source are later steps.

## First ML experiment

[EFHK nowcast results and training commands](docs/efhk-nowcast.md) · [MEPS ensemble and expanded training data](docs/efhk-ensemble-and-training.md)

[EFHK ensemble calibration and FMI ablation](docs/efhk-meps-fmi.md)

## Data sources

| Source | Research use |
| --- | --- |
| [MEPS / HARMONIE-AROME](https://thredds.met.no/thredds/catalog/meps25epsarchive/catalog.html) | Archived 2.5 km regional forecast runs |
| [ECMWF IFS and ENS via Open-Meteo](https://open-meteo.com/en/docs/single-runs-api) | Global and ensemble forecast runs, subject to archive coverage checks |
| [Finnish Meteorological Institute](https://en.ilmatieteenlaitos.fi/download-observations) | Local observations and candidate predictors |
| [Aviation Weather Center](https://aviationweather.gov/data/api/) | Official EFHK METAR source for the reference market |
| [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/request/download.phtml) | Historical METAR archive, cross-checked against AWC |
| [Polymarket APIs](https://docs.polymarket.com/) | Market definitions, outcomes, quotes and trades |

## Repository layout

- `src/weather_market_lab/` — Python package for research code.
- `tests/` — automated checks for the research code.
- `docs/` — source checks, settlement rules and experiment records.

Raw data, generated outputs and credentials stay outside version control.
