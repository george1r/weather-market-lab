# EFHK nowcast, first training run

The target is the increase in the rounded daily maximum after the forecast
cutoff, in classes `0`, `1`, `2` and `3+` °C. These classes describe METAR
outcomes. For example, with a known rounded maximum of 1 °C, the probability of
finishing at 1 °C is the probability of class `0`.

Train one multinomial logistic regression per cutoff at 06:00, 12:00 and
18:00 Helsinki time. Its inputs are the latest temperature, maximum so far,
temperature range since midnight and change over three hours. Compare against
smoothed historical class frequencies and nearest historical analogues
using the latest temperature and maximum. The analogue set contains the
30 nearest days plus ties at the boundary. All three methods use the same test
days, outcome classes and cutoffs.

## Evaluation

The [IEM METAR archive](https://mesonet.agron.iastate.edu/request/download.phtml?network=FI__ASOS)
supplied 206 complete days for EFHK. Use November 7 through December 8 in
2020–2025 and November 7–22 in 2026. A complete day has temperature in all
48 routine slots at :20 and :50. The model conservatively treats each
observation as available 10 minutes after the METAR timestamp. The archive
dates observations and can incorporate subsequent revisions, so this is a
retrospective availability proxy.

For each test year from 2023 through 2026, fit exclusively on earlier years.
This yields 111 held-out days at each cutoff. Lower is better for both Log Loss
and the multiclass Brier score, which sums squared errors across the four
classes.

| Helsinki time | Log Loss, climatology / analogues / logistic | Brier, climatology / analogues / logistic |
| --- | --- | --- |
| 06:00 | 1.245 / 1.200 / 1.170 | 0.675 / 0.649 / 0.629 |
| 12:00 | 0.926 / 0.936 / 0.775 | 0.515 / 0.520 / 0.423 |
| 18:00 | 0.473 / 0.504 / 0.399 | 0.216 / 0.224 / 0.195 |

For the November 23 AWC pilot, fit on all 206 earlier days. The logistic
model assigned 22.5%, 68.2% and 84.4% to the final 1 °C outcome at the three
cutoffs. November 23 is outside the IEM scoring table above.

## Reproduce

```bash
python -m pip install -e '.[ml]'
python experiments/download_iem_efhk.py data/iem/efhk
python experiments/efhk_nowcast.py --iem-dir data/iem/efhk \
  --pilot-snapshot tests/fixtures/efhk-2026-11-23/metar.txt \
  --output artifacts/efhk-nowcast.json
```

The output contains the forecast probabilities for the archived AWC pilot
and the per-day scores for all models on the test dates. The reference run
used NumPy 2.3.5 and scikit-learn 1.8.0. Evaluation covers one station and a
late-autumn window. Separate paired experiments will measure forecast skill
relative to MEPS and market prices on matched dates.

## MEPS coverage check

A separate extraction verified 24 hourly temperatures per day in the MEPS
control run initialized at 12 UTC on the previous date, at grid cell
`x=643, y=417` near EFHK. All 17 dates from November 7 through November 23, 2026
have matching complete METAR days. The source is the [MET Norway forecast
archive](https://thredds.met.no/thredds/catalog/meps25epsarchive/catalog.html).
This coverage check used the deterministic run. The forecast availability
timestamps and paired ensemble training set still need to be established.
