# Stubble replication on 2015 to 2025: protocol

Written on 2026-11-22, before the analysis was run on any past season. This file is committed first so that the
commit time shows the choices below were fixed before any result existed. The analysis code is written after it and
may not change any choice listed here.

## Question

Does the pattern found in Delhi in autumn 2026 repeat in the ten seasons before it? The pattern: on rain-free days,
Delhi's daily PM2.5 rises with the day's exposure to smoke from regional crop fires carried on the 925 hPa wind,
after controlling for boundary-layer height and temperature.

The 2026 season itself is not part of this replication. Its own pre-registered test is separate, has not been run, and
stays reserved (it needs at least 20 rain-free days with PM2.5, and must be run once). Nothing here uses it.

## Unit of analysis

One season is 1 October to 30 November of one year, 2015 to 2025: eleven seasons. Each season is analysed on its own.
Seasons are never pooled into one regression.

## Inputs

| Input | Source | Detail |
|---|---|---|
| Delhi PM2.5 | `data/processed/historical/delhi_pm25_daily.csv` | Mean over Delhi stations of the station-day mean; a station-day needs at least 18 clean hours; a day needs at least 3 stations (chosen now; the live version had no minimum because it had 20 or more stations) |
| Fires | `data/historical/firms/firms_VIIRS_SNPP_SP_{year}.csv` | Suomi NPP only. One sensor exists in every year, so exposure is comparable across seasons. Low-confidence detections are dropped, as live |
| Winds | `era5_pressure_{10,11}_2015-2025.nc` | 925 hPa u and v, 3-hourly, 73.5 to 81.0 E and 27.5 to 32.5 N. The same domain and step as the live pull |
| Controls | `era5_single_{10,11}_2015-2025.nc` | Boundary-layer height and 2 m temperature on the same grid |
| Rain | `era5_precip_{10,11}_2015-2025.nc` | Hourly, 28.0 to 29.0 N and 76.75 to 77.75 E |

## Method (unchanged from the 2026 code)

The existing functions in `scripts/analyze_stubble_transport.py` are imported and used as they are:

1. Each fire releases a parcel that is advected for up to 72 hours along the 925 hPa wind, hourly steps, linear in time
   and bilinear in space, with no tuning factor. A hit is a parcel passing within 60 km of Delhi (28.61 N, 77.21 E).
   Fires already inside that radius are excluded as local.
2. The daily exposure index is the fire radiative power of hits arriving on each IST day.
3. Daily boundary-layer height (the day's maximum) and temperature (the day's mean) are averaged over ERA5 cells within
   60 km of Delhi.
4. A day is wet if the area-mean rain is at least 1 mm, and the two days after a wet day count as washout. Rain-free days
   are the days that are not washout.
5. The analysis window of each season is the dates whose arriving parcels are fully observable: it starts 72 hours
   after the wind record starts (5 October) and ends when the day's last hour is covered (30 November).

## The test, per season

- Days: rain-free days in the window that have Delhi PM2.5.
- Statistic: Spearman partial correlation between the exposure index (925 hPa, lag 0) and Delhi daily PM2.5, controlling
  for boundary-layer height and temperature (`partial_spearman`).
- p-value: `partial_spearman` returns a two-sided permutation p (5,000 permutations, fixed seed). It is converted to a one-sided
  p in the positive direction as p / 2 when the partial correlation is positive, and 1 - p / 2 when it is negative. The
  permutation null is symmetric, so this conversion is exact up to permutation error.
- A season is testable if it has at least 20 rain-free days with PM2.5. A season with fewer is reported as not testable and
  excluded from the summary below. This is the same minimum as the 2026 protocol.

## Decision rule across seasons (fixed now)

The replication holds if both are true:
1. The one-sided p-values of the testable seasons, combined by Stouffer's method (equal weights: z = the standard normal
   quantile of 1 - p for each season, summed and divided by the square root of the number of seasons), give a combined
   one-sided p below 0.05.
2. The median partial correlation across testable seasons is positive.

Otherwise it does not hold. If it does not hold, the dashboard and README say so in plain words.

Always reported, whatever the outcome: every season's n, partial correlation and p-value, the count of seasons with a
positive sign and with p below 0.05, the number of Delhi stations behind each season, and a per-season forest plot.
Early seasons rest on 5 to 7 Delhi stations. That is shown, not hidden.

## Secondary results (reported, not used in the decision)

1. Circular-shift p-value for the same statistic, which respects day-to-day autocorrelation.
2. The same statistic on all days, not only rain-free ones (shows how much rain mattered).
3. The wind-blind baseline: the count of fires within 400 km, on the same days, same controls.
4. Exposure from Suomi NPP and NOAA-20 together, for 2018 onwards.

## Differences from the 2026 version, declared in advance

1. Fire sensor: live 2026 uses NOAA-20 and NOAA-21 near-real-time; the archive has Suomi NPP from 2015 and NOAA-20 from 2018
   in standard processing. The primary uses Suomi NPP alone; secondary 4 shows the two-sensor version.
2. Rain box: 28.0 to 29.0 N and 76.75 to 77.75 E, slightly smaller than the live 28.0 to 29.2 N and 76.6 to 77.8 E.
3. Station minimum: at least 3 Delhi stations per day (the live data always has more).
4. Station composition changes from year to year as the network grew; PM2.5 is a mean over whichever stations reported.

## Run discipline

The analysis is run once. If it fails for a technical reason, only the bug is fixed, no choice above is touched, and each
rerun is listed in the results note. No season is dropped, added or re-weighted after a result has been seen. No threshold is
changed after a result has been seen.

## What a result would and would not mean

A positive replication would say the association between smoke exposure and Delhi PM2.5 on rain-free days, net of boundary-layer
height and temperature, is not specific to 2026. It would not give a share of Delhi's PM2.5 caused by burning: the model has no
vertical mixing, deposition or plume rise, uses one receptor, and the exposure index measures smoke arrival, not mass.

## Results (added after the single run, 2026-11-22)

The script (`historical/stubble_replication.py`, committed before the run) was run once. No technical rerun was needed.
Outputs: `data/processed/historical/stubble_replication.csv` and `stubble_replication_summary.json`.

Under the decision rule above the replication holds: 11 of 11 seasons were testable (38 to 54 rain-free days each), 10 have a
positive partial correlation (median +0.36), 6 are significant on their own at one-sided p below 0.05 (2015, 2016, 2020, 2021,
2022, 2023), and the Stouffer combination gives z = 6.86, a combined one-sided p far below 0.0001. The one negative season is 2017
(-0.09).

Secondary results, as pre-listed:
1. Circular-shift p (respects autocorrelation): only 2022 is below 0.05 (0.044). With about 50 days a season the smallest
   attainable p is near 0.02, so this test has little power at this length.
2. All days instead of rain-free days: similar partial correlations (rain did not drive the result in most seasons).
3. Wind-blind baseline (fires within 400 km): its correlation is higher than the 925 hPa exposure in 10 of 11 seasons. The
   trajectory model therefore adds nothing measurable over a plain nearby-fire count.
4. Suomi NPP plus NOAA-20 (2018 onward): the same sign in every season, and close in size.

Two data facts the protocol did not anticipate, neither a change of method: the hourly rain request ends at 23:00 UTC on 30
November, so the 30 November IST day has no complete rain record and is never counted as rain-free; and 2015 and 2016 rest on 6
Delhi stations, 2017 on 9, and 2018 onwards on 33 to 36.

What the result means: the association between smoke exposure and Delhi PM2.5 on rain-free days, net of boundary-layer height
and temperature, is not specific to 2026. What it does not mean: the wind-driven transport model is better than counting nearby
fires, or that any share of Delhi's PM2.5 is caused by burning.

## Addendum: the 2026 season's own test (fixed 2026-11-22, before it has been run)

The 2026 season is tested once, with the same statistic as the replication, so the two are directly comparable.

- **When:** on the first day that both the live ERA5 winds and the OpenAQ PM2.5 record cover 30 November 2026. OpenAQ and ERA5T each
  run about a week behind, so this is expected around 8 December 2026. It is not run earlier, and the date does not depend on any
  intermediate result: waiting makes the season complete, so it covers the same 5 October to 30 November window as each past season.
- **Window:** 5 October to 30 November 2026 (the past seasons' window), not the longer live window that starts in late September.
- **Days:** rain-free days in that window with Delhi PM2.5 (live OpenAQ, with the stuck-sensor check applied), needing at least 20.
- **Statistic and p-value:** partial Spearman of the 925 hPa exposure (lag 0) with Delhi daily PM2.5, controlling the day's maximum
  boundary-layer height and mean temperature, two-sided permutation p converted to one-sided positive exactly as above.
- **Fires:** the live NOAA-20 and NOAA-21 near-real-time detections (the replication used Suomi NPP; this difference is declared).
- **Reading it:** the result is reported next to the ten past seasons, whether or not it is significant. A positive and significant
  result adds one season to the replication; a null result is shown as a null.
- **Once:** it is not rerun for a different outcome. A technical failure is fixed without changing any choice here, and listed.

### Amendment (2026-11-22, still before any 2026 result): run date set to 1 December

The author set the run date to 1 December 2026. OpenAQ and ERA5T each run about a week behind, so on that date the data will not
reach 30 November. The rule is therefore: the test runs once on 1 December 2026, over 5 October to the last day on which both the
live 925 hPa winds and the OpenAQ PM2.5 record are complete (expected around 24 November). Everything else in the addendum is
unchanged. The shorter window is declared in the results, and it means this season covers a little less of the late-November
decline than each past season does. The date was set by the author, not by any result.

### Second amendment (2026-12-07, still before any 2026 result): the 1 December run did not happen

The test was not run on 1 December and no rain-free partial correlation for 2026 has been computed. The daily pipeline had also
been failing for two weeks, so the ERA5 winds and rain stopped in mid-November and are being fetched now.

- **Window:** back to the originally fixed 5 October to 30 November 2026. The shorter window of the first amendment existed only
  because of the 1 December date, and by now OpenAQ and ERA5T both cover 30 November. This season therefore uses the same window as
  each past season.
- **When:** once, on the first day the 925 hPa winds and the rain record cover that window.
- **Code:** `historical/stubble_2026_test.py`, committed before the run. Delhi PM2.5 is computed as the live pipeline always has
  (hourly mean over Delhi stations, a day needing 18 hours). It refuses to run twice.
- **Also reported, not used to judge it:** the circular-shift p, the wind-blind count of fires within 400 km and the all-days
  correlation, as for the past seasons.
- **What had already been visible:** the live dashboard has shown the 2026 association over all days (rain included) throughout the
  season. Neither choice above depends on it.

### 2026 result (run once on 2026-12-10)

Run once with `historical/stubble_2026_test.py` over 5 October to 30 November 2026, after the winds and rain covered the whole
window (no missing wind steps, no missing rain days). No technical rerun was needed and none was made. Fires came from VIIRS
NOAA-20 and NOAA-21 near-real-time detections, so the sensor differs from the Suomi NPP series used for the past seasons.

- **Days:** 57 in the window, 50 with Delhi PM2.5, 40 of those rain-free (the rule needed at least 20). Missing PM2.5 days
  (18 Oct, 24 to 27 Oct, 3 to 4 Nov) are source gaps and stay excluded.
- **Pre-registered statistic:** partial Spearman of lag-0 smoke exposure with Delhi PM2.5, controlling boundary-layer height and
  temperature, rain-free days: rho = +0.41, n = 40, one-sided p = 0.0046 (two-sided 0.0092). Positive and significant, so 2026
  adds one season to the replication.
- **Reported, not used to judge:** circular-shift p = 0.125 (not significant once day-to-day autocorrelation is respected); the
  wind-blind count of fires within 400 km gives rho = +0.51, p = 0.0016, higher than the wind-driven exposure; the all-days
  correlation is +0.51 (n = 50).
- **Reading:** as in the past seasons, the signal is real but is not evidence that the wind model adds anything beyond a plain
  fire count, and it is not a share of Delhi's PM2.5 attributable to burning.
