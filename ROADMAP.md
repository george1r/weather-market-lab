# Research roadmap

Work in milestones. For each experiment, record the source and data version,
time range, forecast horizon, split dates, model settings and metrics, including
null or negative results.

| Milestone | Work | Evidence of completion |
| --- | --- | --- |
| 0. Repository | Establish the package, tests and research documentation. | Reproducible local Python setup and a versioned EFHK rule specification. |
| 1. Resolution | Parse EFHK METAR and compute the local-day maximum from an AWC snapshot. Reconstruct the applicable snapshot and reconcile official outcomes. | Parser tests and an audit of agreement on resolved markets, with reasons for mismatches and missing labels. |
| 2. Data and EDA | Collect raw EFHK METAR, MEPS and ECMWF runs, and Polymarket quotes, trades and outcomes. Compare the Iowa archive with AWC. Build a point-in-time DuckDB/Parquet dataset and profile coverage, errors and atmospheric regimes. | Persist forecast initialization, validity and availability times, observation and quote availability, event rules and outcome provenance. Verify as-of joins at each decision time. |
| 3. Forecasting | Compare M0 raw MEPS and ECMWF, M1 trailing mean error correction, M2 linear conditional error model and M3 CatBoost and multi-model blending. | Chronological splits and walk-forward fitting. Compare MAE and RMSE by decision horizon on the same station dates. |
| 4. Calibration and pricing | Convert forecast distributions to outcome probabilities using the event's settlement rules. Compare with simple error distributions and timestamp-matched market probabilities. | Multiclass Brier score, log loss and reliability plots with sample sizes. Fit and check calibration on separate chronological periods. |
| 5. Backtest and paper trading | Simulate decisions against executable bid/ask and available depth, including fees, slippage and size limits. Expose data, forecasts and paper fills in Streamlit. | Report net PnL and maximum drawdown out of sample and record data gaps, fill assumptions and sensitivities. |

For forecast correction, start with the signed residual
`observed maximum - forecast maximum`, defined for each model and decision
horizon. Fit only on observations that would already have been available at
the decision time. Use market probabilities for forecast comparison and
executable prices for the separate trading simulation.

## External baseline

[Weather Edge](https://github.com/jattree/weather-edge) is
[MIT-licensed](https://github.com/jattree/weather-edge/blob/main/LICENSE).
Its authors [report](https://github.com/jattree/weather-edge/blob/main/docs/FINDINGS_2026-09.md)
market log loss of 1.31 versus 1.59 for their model across 697 events at their
36-hour decision horizon. The [scoring script](https://github.com/jattree/weather-edge/blob/main/scripts/score_vs_market.py)
anchors that horizon to the end of the station's local day and uses normalized
last traded prices as market probabilities. These are upstream results and
have yet to be reproduced on EFHK.

Its historical label method, described in the upstream README, includes SPECI
and six-hour maximum remarks. The reviewed EFHK market excludes both. Use the
scoring design as a reference and validate EFHK labels and market timestamps
independently.

## Later milestones

- V2: intraday nowcasting with neighboring FMI and Digitraffic stations,
  spatial temperature gradients and air-mass advection.
- V3: test EMOS, NGBoost, quantile regression, Kalman filtering, temporal
  transformers and graph neural networks where simpler models leave a
  measurable error.
- V4: test satellite and radar predictors, cloud motion, solar radiation,
  Gulf of Finland water temperature and snow cover.
- V5: portfolio construction, simulated execution and risk management after
  out-of-sample evidence of an edge after costs.
- V6: extend to other stations with independently checked market rules.
