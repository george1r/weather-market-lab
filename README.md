# Weather Market Lab

Hyperlocal probabilistic weather forecasting and quantitative pricing of weather
prediction markets. The initial research site is Helsinki-Vantaa Airport (EFHK).

The target is the maximum reported by eligible routine airport observations on
the station's local date, under the rules of the specific Polymarket event. We
test whether station-specific forecast corrections improve outcome probabilities
relative to contemporaneous market prices. Trading profitability remains an
open empirical question.

[Research roadmap](ROADMAP.md) · [EFHK resolution rules](docs/efhk-resolution.md)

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
