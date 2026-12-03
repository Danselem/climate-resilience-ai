# ADR-014: Fire as ward-level detections

**Status:** accepted · 3 December 2026

## Context

§3 question 7 asks which wards recorded the most fire detections per km². Fire
is unlike the other hazards in the pilot: it is an event dataset, not a grid, so
a point can be assigned to a boundary without inventing resolution. That makes
it the only hazard legitimately publishable per ward.

## Decision

**NASA FIRMS VIIRS S-NPP, 375 m, standard processing, 2012–2025.** Five-day
windows are the API's maximum; 1,023 windows were downloaded and cached
individually, so a failure resumes instead of restarting.

**Low-confidence detections are excluded** (1,014 of 20,499). They are mostly
hot surfaces, not fires, and including them would inflate every ward.

**Detections are assigned by point-in-polygon** against the 2020 ADM4 layer, and
divided by ward area. A fire straddling two wards is counted once, in the ward
containing the detection point.

**Zero is published.** A ward-year with no detections is a measurement, not a
missing value, and the envelope says a zero means "no detection at this
resolution", not "no fire".

## Consequences

- §3 coverage rises to 5 of 7. Fire answers at ward, place and municipality
  level; it is the only hazard where that is true.
- The record starts in 2012, not 1980. Any comparison with the climate series
  has to say so, and the prompt does.
- A detection is not a fire: one fire appears in several overpasses, and smoke
  or cloud suppresses detection. The caveats travel in the envelope.
- 1,554 rows (110 wards × 14 years plus the municipality), published with
  zeros included.

## Revisit triggers

- A burnt-area product (MODIS MCD64A1) becomes available: area burned is a
  better measure than detection counts, and would need a new indicator, not a
  redefinition of this one.
- The 2026 ward delimitation is adopted: the assignment layer changes and every
  fire row must be rebuilt.
