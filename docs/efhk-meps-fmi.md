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
