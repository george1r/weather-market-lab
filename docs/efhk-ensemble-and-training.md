# EFHK ensemble replay and expanded training data

## METAR training archive

The extended archive covers November and December of 2020–2025. All
observations used for fitting precede November 1, 2026. November 1–23, 2026
is the fixed evaluation period at 06:00, 12:00 and 18:00 Helsinki time. The
10-minute assumed reporting delay is unchanged from the earlier experiment.

| Training inputs | Complete training days | Log Loss | Brier Score |
| --- | ---: | ---: | ---: |
| Original seasonal archive, temperature | 190 | 0.91526 | 0.51202 |
| November–December archive, temperature | 362 | 0.88584 | 0.49324 |
| November–December archive, temperature, wind and pressure | 362 | 0.88153 | 0.49167 |

The extra inputs are sustained wind speed, its components derived from the
reported bearing, the latest METAR QNH and the three-hour change in QNH.
For variable wind the directional components are set to zero while the
reported speed remains available. The weather model uses the same four
temperature features and the same logistic regression as the baseline.
Morning Brier Score increases from 0.78856 to 0.80268 when wind and pressure
are added to the expanded temperature model.

```bash
python -m pip install -e '.[ml]'
python -m experiments.download_iem_efhk data/iem/seasonal
python -m experiments.download_iem_efhk --full-season data/iem/nov-dec
python -m experiments.download_iem_efhk --test-november data/iem/test-november
python -m experiments.efhk_metar_weather \
  --baseline-dir data/iem/seasonal --full-dir data/iem/nov-dec \
  --test-dir data/iem/test-november --test-start 2026-11-01 \
  --output artifacts/efhk-weather-probabilities.json
```

All three models forecast the same four classes of additional rounded
daily maximum, 0, 1, 2 and 3+ °C. Fit and evaluation input windows should
be kept in separate directories.

## MEPS ensemble

The experiment uses the five archived members initialized at 12 UTC on
the preceding day, all at the same grid cell near EFHK. Use a single
cycle for all three decision times. The recorded modification time of
each NCML catalogue entry precedes the first decision time and is a
proxy for the archive publication time.

MEPS alone counts the rounded daily maximum of each member. For the
METAR variant, first evaluate each member's maximum over the remaining
hours and then assign all probability below the observed maximum to
its contract. The primary replay adds 0.1 to each contract count before
normalizing, so an unrepresented contract incurs a finite penalty.
It also records empirical probabilities and alternative pseudocounts
0.25 and 0.5. The same contract bands are used by both forecasts and
by normalized archive prices. The forecasts' spread comes from the
members rather than an imposed Gaussian standard deviation.

Download any selected dates with `python -m experiments.download_meps_efhk
data/meps/efhk DATE [DATE ...]`. Each date contains the source catalogue and
five ASCII point extracts. The evaluation CLI takes those directories,
the AWC captures in `awc-<day>/metar.txt` and `metadata.json`, plus the monthly
market replay JSON. The replay has an `outcomes` array with date, hour,
outcome, market and won keys. The output exposes each member's remaining
daily maximum and its spread for joining to future training datasets.

[MET Norway archive strategy](https://github.com/metno/NWPdocs/wiki/MEPS-AA-archive-strategy)
· [IEM METAR archive](https://mesonet.agron.iastate.edu/request/download.phtml?network=FI__ASOS)

### Five-member replay results

Test dates were November 1, 5, 9, 13, 17, 21 and 23, 2026. All five members
were retrieved per day, giving 21 decision-time forecasts. Scores below
use the original market bands, so they differ from the earlier
control-run comparison on a common coarsened partition.

| Method | Log Loss | Brier Score |
| --- | ---: | ---: |
| Five-member MEPS, pseudocount 0.1 | 1.38680 | 0.66687 |
| Same ensemble with the METAR update | 0.81348 | 0.42280 |
| Normalized Polymarket prices | 0.40271 | 0.26156 |

The METAR update lowered daily mean Log Loss on all seven dates. All three
positive pseudocount settings gave the same direction of improvement.
With raw counts alone, the winning outcome had zero members in 3 of 21
unadjusted forecasts and 2 of 21 METAR-updated forecasts. For the raw log-loss
sensitivity only, these zeros receive a numerical floor of 1e-6.
At 18:00 Log Loss was 0.09854 for the updated ensemble and 0.09577 for the
market. The replay covers one cycle on seven dates. The operational
time-lagged product combines members from multiple cycles.

```bash
python -m experiments.efhk_meps_ensemble \
  --archive data/meps/efhk --metar data/awc/replay \
  --market-replay data/polymarket/november-replay.json \
  --dates 2026-11-01 2026-11-05 2026-11-09 2026-11-13 \
          2026-11-17 2026-11-21 2026-11-23 \
  --output artifacts/efhk-ensemble-replay.json
```
