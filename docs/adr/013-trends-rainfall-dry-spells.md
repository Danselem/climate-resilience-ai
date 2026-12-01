# ADR-013: Trends, rainfall and dry spells

**Status:** accepted · 1 December 2026

## Context

Specification §3 asks for four things the pilot could not answer: whether hot
days are increasing (Q1), how rainfall has changed since 1980 (Q2), whether dry
spells are longer (part of Q2), and how both compare with the 1980s. The mart
held annual heat counts, population and flood exposure only, so every one of
those questions was refused.

Two constraints shaped the answer:

* **Resolution.** The climate grid is 0.25° — five cells across the metro. A
  ward-level climate figure would describe which cell the ward falls in, not the
  ward. Ward-level climate series remain unpublished.
* **Data on hand.** Daily Tmax was already acquired. Rainfall needed one new
  variable from the same source; no new provider, licence or credential.

## Decision

**Add precipitation as a separate catalogue entry, not a new variable in the
existing artifact.** `era5_openmeteo_precip` has its own raw payloads, processed
Parquet, version and checksum. Adding a column to the temperature artifact would
have changed its checksum and provenance for a variable it does not contain.

**Three annual series and three trends.**

| Indicator | Unit | Definition |
|---|---|---|
| `annual_precipitation_mm` | mm | calendar-year total |
| `max_consecutive_dry_days` | days | longest run below 1 mm within a year |
| `hot_days_trend_per_decade` | days/decade | Sen's slope of annual hot days |
| `precipitation_trend_per_decade` | mm/decade | Sen's slope of annual rainfall |
| `dry_days_trend_per_decade` | days/decade | Sen's slope of the longest dry spell |

**Mann–Kendall and Sen's slope, not ordinary least squares.** Sen's slope is the
median of pairwise slopes, so a single anomalous year does not dominate it.
Mann–Kendall is rank-based and does not assume normal residuals, which annual
rainfall does not have. Both are implemented in
`indicators/climate.py` and tested against series with known answers.

**A non-significant trend is published, with its p-value.** Withholding it would
leave "has it changed?" unanswerable rather than answered honestly. The
p-value travels in the envelope's warnings, and the assistant is instructed
never to call a slope with p ≥ 0.05 an increase.

**Trends are computed from the mart, not from rasters.** `build_trend_indicator`
reads the published annual rows, so the trend is a function of the same values a
reader can cite, and cannot drift from them.

## Consequences

- §3 coverage rises from two questions to four. Hot-day and rainfall change are
  answered at municipality and grid-cell level; ward-level climate questions are
  refused with a reason that names the grid.
- The guard is no longer a flat refusal of rainfall. It refuses *ward-scoped*
  climate questions and allows metro ones — the first scope-dependent refusal in
  the system, and the riskiest edit in this change.
- The assistant now has nine indicators. A longer tool description is needed for
  reliable selection, and this model (nova-micro) loops on some of them.
  Measured: 49 of 51 gold items, with two request-limit aborts on questions the
  tools can answer.
- Reanalysis is not a gauge. Daily precipitation in ERA5 is smoothed, and a
  0.25° cell is an areal average; both are recorded as limitations rather than
  corrected.

## Revisit triggers

- A gauge network (SAWS or DWS) becomes available: compare reanalysis against it
  and publish the difference rather than replacing the source silently.
- Projections are acquired: the trend method is the right frame for observed
  change and the wrong one for scenarios; projections need their own ADR.
- A ward-level climate product appears at finer resolution: the scope refusal
  becomes wrong and must be removed with the data, not before it.
