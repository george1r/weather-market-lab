# EFHK contract resolution

Reference event verified in the official Rules panel on 2026-11-24.
Apply this specification to the reference event and verify the rules of each
additional historical contract before constructing its target.

## Eligible observations and temperature

1. Read the raw Aviation Weather Center (AWC) observations for EFHK. Exclude
   lines starting with SPECI. Keep routine reports with or without a METAR
   label, including reports at times such as :20 and :50.
2. Within each report, prefer the `RMK` token consisting of `T` and eight
   digits. Its first digit gives the sign (0 positive, 1 negative), the next
   three give tenths of a degree Celsius, and the last four describe dew
   point. Six-hour and 24-hour temperature extrema are outside this rule.
3. When that remark is absent, use the whole-degree temperature from the
   body temperature/dew-point group. For example, `M11/M17` gives −11°C.
   Skip temperature-less reports when computing the maximum.
4. Interpret `DDHHMMZ` in UTC, then use `Europe/Helsinki` to determine the
   local date, including daylight saving time. For 2026-11-24 the eligible
   observation interval is `[2026-11-23 22:00Z, 2026-11-24 22:00Z)`.
   The AWC query's 30-hour window is wider than that interval.
5. Maximize the values in tenths of a degree Celsius, then round the maximum
   to the nearest whole degree, with exact halves toward the higher integer.
   With integer tenths `t`, use `(t + 5) // 10`. For example, −8.5°C
   becomes −8°C. Use the event's own outcome bounds to map the resulting
   integer to a contract.

## Publication, corrections and missing data

- The ordinary settlement read is taken after AWC publishes the first
  routine report for the following local date, or at 23:59 Eastern Time
  (`America/New_York`) on the following calendar date if that report has
  yet to appear. Publication time and the UTC observation timestamp are
  distinct. The official raw URL's `date` parameter defines a query window.
- At a given observation time the version shown by AWC at the settlement
  read governs, whether or not its text contains `COR`. Changes after the
  ordinary cutoff are outside the ordinary settlement rules.
- If AWC has no qualifying report by the Eastern Time deadline, the fallback
  is the Weather Underground Daily Observations table. If neither source has
  sufficient data by then, the event settles to its lowest bracket.
- Polymarket may extend the market for up to seven Eastern Time calendar days
  after the original release if data sufficient for settlement is clearly
  erroneous due to technical or operational error or interference. An
  eligible correction can settle the market. If none appears, use the
  market's published clarification.

## Current engine scope

The initial engine accepts a single raw AWC response and its UTC query bounds.
It deduplicates identical lines and raises an error if distinct versions
for one EFHK observation time coexist in the input. File order and the
presence of `COR` do not identify which version was shown at settlement.
The engine returns the unrounded and rounded maxima with their source report.
If the snapshot contains no qualifying temperature, it returns an empty result.
Snapshot capture, the ordinary cutoff, fallback selection and clarifications
belong to the next settlement validation step.

## Evidence to retain

Store the raw response, its query bounds, retrieval time in UTC, and the
versioned market description. When reconstructing the ordinary read, preserve
the first-seen publication of the next-day report and any observation
revisions. A modern historical response alone can contain corrections made
after the market's cutoff. Use confirmed outcomes for settlement validation
and preserve missing or ambiguous observations as such.

## Sources

- [Official Polymarket reference event](https://polymarket.com/event/highest-temperature-in-helsinki-on-november-24-2026)
- [AWC raw EFHK query specified in the rules](https://aviationweather.gov/api/data/metar?ids=EFHK&format=raw&date=2026-11-25T01:00:00Z&hours=30)
- [AWC Data API documentation](https://aviationweather.gov/data/api/)
