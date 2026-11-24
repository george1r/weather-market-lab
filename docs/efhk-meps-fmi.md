# EFHK ensemble calibration and FMI observations

This experiment asks whether calibrating the MEPS ensemble improves the
probabilities of the EFHK settlement bands and whether airport and neighbouring
FMI measurements add skill after that calibration. All variants use the same
market dates, bands and 06:00, 12:00 and 18:00 Helsinki cutoffs.

## Data and time of availability

- MEPS uses five members of the 12 UTC cycle from the previous day, restricted to
  the existing EFHK grid cell. We validate the initialization, grid cell and all
  24 hourly validity timestamps. For evaluation we also require each surface
  file's THREDDS catalogue timestamp to precede the first cutoff. Older training
  entries can have later archive modification times, so their original release
  times cannot be verified in the same way. Their initialization and archived
  lead times are still checked.
- The daily target is the maximum of all qualifying routine METAR observations
  for the local day, using IEM for training and archived AWC reports for testing.
  At each cutoff, only METAR observations at least 10 minutes old contribute to
  the observed maximum. This represents an assumed delay because the replay
  lacks individual historical receipt timestamps.
- Use FMI measurements at Vantaa (100968), Harmaja (100996), Kumpula (101004)
  and Röykkä (101149). Features are the airport's changes over 1 and 3 hours,
  three station-minus-airport differences and the average changes across the
  three neighbours over 1 and 3 hours. The last 10-minute time slot must be at
  least 20 minutes old. The 30- and 60-minute checks use the same procedure with
  longer assumed delays. No input is interpolated from future observations.
  Missing rows are excluded from every compared model.
- Polymarket is a forecast benchmark from the cached replay. We normalize its
  archived YES prices within each set of mutually exclusive temperature bands.

[MET Norway archive strategy](https://github.com/metno/NWPdocs/wiki/MEPS-AA-archive-strategy)
· [FMI WFS time series](https://en.ilmatieteenlaitos.fi/open-data-manual-time-series-data)
· [IEM METAR archive](https://mesonet.agron.iastate.edu/request/download.phtml?network=FI__ASOS)

## Models

1. **MEPS + METAR** is the existing five-member count forecast with 0.1
   pseudocount per band. It places mass below the observed maximum into the
   band containing that maximum.
2. **Calibrated** uses a latent Gaussian for the remaining maximum. Its center
   is the median of member maxima plus a learned bias. Its variance is the
   ensemble variance plus a learned residual variance. The final distribution
   rounds the latent maximum and takes its maximum with the already observed
   rounded maximum. For a day whose final maximum was already reached, the
   training likelihood therefore includes all remaining temperatures that
   would leave the reported maximum unchanged.
3. **Calibrated + FMI** adds a regularized linear shift of that center, using
   standardized local features. Both variants fit separately by cutoff and
   minimize the training Log Loss of the rounded daily maximum. All
   standardization and fitting use days strictly before the first test date.

The forecast is scored on the original contract bands. Log Loss measures the
probability of the realized band. Multiclass Brier Score is the sum of squared
probability errors over all bands, averaged across cutoffs.

## Reproduction

The initial training sample takes every third date from November 1 through
December 31, 2025. It is fixed by calendar date. The test period is November
1–23, 2026.

```bash
python -m pip install -e '.[ml]'

python -m experiments.download_iem_efhk --full-season data/iem/nov-dec
python -m experiments.download_fmi_efhk data/fmi 2025-11-01 2026-01-01
python -m experiments.download_fmi_efhk data/fmi 2026-11-01 2026-11-24

train_days=$(python -c 'from datetime import date, timedelta; print(*(date(2025, 11, 1) + timedelta(days=k) for k in range(0, 61, 3)))')
test_days=$(python -c 'print(*(f"2026-11-{i:02}" for i in range(1, 24)))')
python -m experiments.download_meps_efhk --historical-training data/meps/train $train_days
python -m experiments.download_meps_efhk data/meps/test $test_days

python -m experiments.efhk_meps_fmi \
  --train-meps data/meps/train --test-meps data/meps/test \
  --test-dates $test_days --iem data/iem/nov-dec \
  --awc data/awc/replay --fmi data/fmi \
  --market-replay data/polymarket/november-replay.json \
  --output artifacts/efhk-meps-fmi.json
```

The AWC directory contains the existing replay slices in
`awc-<day-of-month>/metar.txt` and `metadata.json`. The market replay format
is described in [the ensemble experiment](efhk-ensemble-and-training.md).
The output records all training inputs, test probabilities and omissions.

## Results

The run used 21 matched training dates (63 rows) from November–December 2025
and 23 test dates (69 rows) from November 1–23, 2026. All scheduled cutoffs
were present. The test target fell in the resolved Polymarket band every day.
On the seven dates from the previous ensemble replay, the baseline
probabilities match the earlier result.

| Forecast | Mean Log Loss | Mean Brier Score |
| --- | ---: | ---: |
| MEPS + METAR | 0.59923 | 0.28076 |
| Calibrated | 0.54798 | 0.32814 |
| Calibrated + FMI, 20 minutes | 0.57772 | 0.36322 |
| Normalized Polymarket prices | 0.42185 | 0.25913 |

| Helsinki cutoff | MEPS + METAR LL / Brier | Calibrated LL / Brier | Calibrated + FMI LL / Brier | Market LL / Brier |
| --- | ---: | ---: | ---: | ---: |
| 06:00 | 0.80413 / 0.39795 | 0.76754 / 0.45404 | 0.80220 / 0.48317 | 0.70243 / 0.42002 |
| 12:00 | 0.69312 / 0.33359 | 0.65581 / 0.38344 | 0.74238 / 0.48171 | 0.44691 / 0.28208 |
| 18:00 | 0.30044 / 0.11072 | 0.22058 / 0.14695 | 0.18858 / 0.12478 | 0.11620 / 0.07529 |

Calibration improved mean Log Loss on 6 of 23 dates. The largest reductions
occurred on November 22 and 5, with daily mean changes of −2.135 and −1.514.
The mean reduction across the entire test set was 0.051. The minimum realized
band probability rose from 0.0164 to 0.1442 after calibration, while mean
Brier Score increased by 0.047. The paired 95% block-bootstrap range for
the mean Log Loss change was [−0.285, +0.123].

FMI improved both scores at 18:00 relative to the calibrated model and
worsened both scores in aggregate. The primary FMI variant had a paired
mean Log Loss increase of 0.030 with a 95% block-bootstrap range of
[−0.035, +0.114]. These intervals resample 10,000 circular blocks of
three dates, with the three cutoffs kept together within each date.
They describe uncertainty over the observed test period.

| Assumed FMI delay | Mean Log Loss with FMI | Mean Brier Score with FMI |
| --- | ---: | ---: |
| 20 minutes | 0.57772 | 0.36322 |
| 30 minutes | 0.56950 | 0.34963 |
| 60 minutes | 0.53554 | 0.33418 |

Each delay uses the same dates with separately fitted models. Performance
depends on the lagged temperature snapshot, and the 60-minute run gives a
lower mean Log Loss with a higher Brier Score than calibration alone. The
20-minute variant is the primary comparison. The delays describe simulated
availability because historical arrival timestamps were unavailable.

The ensemble calibration is promising as protection against very low
probabilities on difficult days. The evidence on neighbouring stations is
mixed, and the period is too short to establish a stable aggregate gain.
Normalized market prices lead all three variants on both aggregate
scores in this replay.
