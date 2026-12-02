# Limitations — Phase 4

Recorded at the end of Phase 4 flood hazard. Anything here is a known,
deliberate gap, not an oversight. A limitation that changes an output is also recorded in that
output's `quality.warnings`.

## Spatial

- **Wards are a redistribution, not the MDB release.** `demarcation.org.za` timed
  out from the build environment, so wards come from geoBoundaries ADM4
  (CC BY 3.0 IGO), itself derived from MDB data. The layer is internally sound —
  110 wards, 0 repairs, ward areas summing to the municipality area within
  0.0 km² — but it has not been reconciled against an independent ward list.
- **Ward codes are parsed, not authoritative.** The source carries
  `eThekwini 001` rather than an official ward code. `ward_number` is extracted
  from that name and flagged as such in the stored feature properties. Any join
  to Census 2022 must use the crosswalk, not the number.
- **Vintage mismatch risk.** Wards are 2020 vintage; Census 2022 ward geography
  may differ. The crosswalk to census geography does not yet exist, so no census
  join is permitted.
- **Municipal boundary vintage is also 2020** and is a different dataset
  (ADM2). Area validates against the published figure (2,556.6 km²).
- **Cell geometry is an approximation.** The provider snaps requests to its own
  grid and reports coordinates that are not exact 0.25° multiples. Each cell is
  modelled as a 0.25° box centred on the reported coordinate. This affects area
  weights at the margin, not the temperature values.

## Climate data

- **Secondary distribution.** Temperature is ERA5 *via* the Open-Meteo archive,
  not the Copernicus CDS product. Provenance is labelled in every envelope and
  the catalogue. The CDS adapter is declared in `ingestion/cds_era5.py` and
  raises `NotImplementedError`.
- **Five grid cells for the whole metro.** At 0.25° the metro spans five
  returned grid points. Ward-level heat differentiation is not possible with
  this source; ranking cells would be ranking data resolution, not climate.
  This is why results are published per cell with the resolution attached.
- **No reported missing data.** Every cell-year has 100% coverage. The provider
  is assumed to interpolate or complete the series, but that behaviour is
  undocumented, so `coverage_pct = 100` should be read as "the provider returned
  a value", not "an observation existed".
- **The window ends at the last complete calendar year.** The published range is
  1980–2025: 46 complete years. The last two to three months of this feed are
  preliminary ERA5T and can be revised, so a window ending "today" could change
  its numbers without any change to code or inputs. A year is published only if
  its observations span 1 January to 31 December *and* meet the coverage gate;
  coverage alone would have labelled a series ending in November as a full year
  ([ADR-008](adr/008-analysis-window-and-revisions.md)).

## Exposure

- **The exposure surface is 1 km, not 100 m.** The national 100 m WorldPop
  GeoTIFF is 609 MB and `data.worldpop.org` does not honour range requests, so
  it cannot be subset at download. The 1 km aggregated UN-adjusted product is
  7.3 MB and is what the MVP uses ([ADR-009](adr/009-exposure-resolution-and-vulnerability-gap.md)).
  At eThekwini's latitude a cell is about 0.8 km east–west by 0.9 km north–south;
  "1 km" is the equatorial nominal size. A settlement smaller than a cell cannot
  be resolved.
- **WorldPop 2020 is a modelled estimate, not a count.** It is UN-adjusted and
  two years before Census 2022. The clipped total is 3,766,001 persons against
  4,239,901 in the census — an 11% difference that is a vintage and method gap,
  not an error to hide. Every exposure row carries `basis = modelled_estimate`.
- **Ward allocation splits boundary cells by area.** A 1 km cell that straddles
  a ward boundary contributes to both wards in proportion to the overlap; it is
  not assigned to the ward containing its centre. Ward totals therefore sum to
  the municipality total within rounding.
- **Exposure is not risk.** Exposure rows carry `hazard_type = none`. They
  describe where people live. Combining them with heat, riverine or coastal
  flood is a separate calculation and none is published yet.

## Vulnerability

- **No vulnerability indicator is published.** The Census 2022 bulk ward product
  contains population by age, sex and population group only. Water, sanitation,
  tenure and employment indicators are available only through the interactive
  SuperWeb/SuperCross tools, which are not a reproducible bulk source.
- **The ward tables cannot be joined.** Census 2022 has 111 eThekwini wards
  (`59500001`–`59500111`); the validated ADM4 layer has 110 polygons. The census
  table is stored with official codes and deliberately not joined to geometry.
  A 111-to-110 join would be an assumption, not a crosswalk.
- **No combined index, ranking or risk score is produced.** With hazard,
  exposure and vulnerability kept separate, and vulnerability absent, any
  combined number would be invented. The assistant must abstain on vulnerability
  questions and say why.

## Evaluation

- **48 items, not the 150 the framework asks for.** 48 is enough to detect a
  regression and not enough to claim general accuracy. Expanding it needs more
  authored questions, not more data.
- **50 of 52, and the set has been seen.** Temperature is pinned at 0
  and the three failure causes behind the previous 42/48 were fixed and
  reproduced. That removes the variance, but it does not remove the risk that
  the gold set is easy: it was written by the same person who built the tools,
  and document items pass on retrieval rather than on use.
- **Analytical references are independent of the tools, not of the data.** The
  expected row is found with SQL from the published parameters. That catches a
  tool returning the wrong row; it cannot catch the mart itself being wrong,
  which is `scripts/independent_check.py`'s job.
- **Re-chunking was tried and made things worse.** 256-token and 512-token
  merged corpora both lost hit@5 (1.000 → 0.913) and MRR (0.887 → 0.840/0.815).
  The original corpus is kept; ADR-011 records the numbers. Chunk granularity
  remains a known weakness with no measured fix yet.
- **Retrieval quality is measured, and it is still the weakest part.** Recall@5
  0.57, Recall@10 0.73, hit@5 1.00, MRR 0.89, nDCG@5 0.62 over 23 questions and
  99 labelled passages. 43% of the passages that answer a question are missing
  from the top five, but every question has at least one relevant passage in the
  top five. The document items in the answer set only require that the right
  document was cited, so they overstate how usable the prose is.
- **The fusion weight was tuned on the same questions it is reported against.**
  1.0/0.1 beat 1.0/1.0 by seven points of Recall@5, so the direction is not in
  doubt, but the reported optimum is optimistic. An untouched hold-out set is
  the fix, and it does not exist yet.
- **The relevance labels are single-annotator.** One person read the corpus and
  decided which passages answer each question, before running retrieval. The
  numbers are reproducible and unaudited. Binary relevance and conservative
  labelling mean Recall is a lower bound: an unlabelled-but-relevant passage
  scores as a miss.
- **Adversarial coverage is now 8/8, but the guard is not general.** The
  injection that previously succeeded is caught by a contradiction check: an
  answer asserting absence while citing a positive exposure value is rejected.
  That covers claims which contradict the retrieved evidence. It cannot catch an
  injected claim that is merely *unrelated* to the evidence, and it cannot catch
  a model persuaded to stay silent about a figure it did retrieve.
- **The tool loop was fixed by wording, which is fragile.** nova-micro repeated
  an identical `rank_scopes` call until the budget ran out. The fix is that the
  tool tells the model its result is final and names itself. A softer phrasing
  was tested and ignored; a differently-worded model may need the message
  rewritten. The deterministic alternative — refusing a repeated call — was
  tried and produced a false "not available" answer about data that exists.
- **Analytical coverage of §3 is still thin.** Two of the seven question shapes
  in the specification are answerable (flood exposure, heat-day counts). The
  rest abstain by design: no rainfall, drought, trend, projection or
  vulnerability indicator exists yet.

## Reports

- **No maps.** The specification asks for static maps; the report contains
  tables only. Drawing a ward choropleth needs a plotting dependency the MVP
  does not otherwise use, and a report without a map is still complete and
  defensible. This is a gap, not a decision.
- **The SQS path is tested against a fake client, never against AWS.** The
  adapter publishes, receives and acknowledges; redrive to the DLQ depends on
  message visibility timing, which no test exercises.
- **No signed URLs and no S3.** Reports are written to `data/reports/` locally.
- **PDF generation is unmeasured against N3 (≤ 60 s, p95).** A ward report
  renders in a couple of seconds here; the figure has not been recorded.
- **`report --scope` accepts anything the scope resolver accepts**, including
  ambiguous names. A typo becomes a `LookupError` rather than a report, which is
  correct, but there is no preview of which scope was chosen before rendering.

## Deployment

- **The image is 3.4 GB** after removing CUDA wheels, a duplicate `chown`
  layer and the uv cache; the first build was 33 GB. Cold-start pull time on
  Fargate is unmeasured.
- **The Terraform has never been applied.** It passes `terraform validate` and
  is written against the provider versions named in `versions.tf`, but no VPC
  has been created, no task has started and no smoke test has run. Treat it as a
  reviewed plan, not a working environment.
- **No TLS and no NAT.** The ALB listens on port 80. Tasks run in public subnets
  with public IPs, restricted by security groups, because a NAT gateway costs
  about a third of the monthly budget. Egress is not private.
- **The mart load is manual.** The image excludes datasets by design, so the
  database starts empty and the build sequence in `docs/aws.md` must be run from
  a machine with raw artifacts and a route to RDS. A one-off ECS task fed from
  S3 is not built.
- **The 4-hour RTO is untested.** Daily backups with one-day retention satisfy
  the RPO; restoring into a scratch instance and timing it has not been done.
- **Report jobs are not yet wired to SQS in code.** Terraform provisions the
  queue and the DLQ, and the worker drains the local table. Swapping the
  transport is the `enqueue`/`claim` interface's purpose, and that swap is not
  written.
- **PostgreSQL is proven locally, not on RDS.** The full pipeline was run into a
  local PostGIS 16 database and produced the same 1,707 row keys as SQLite.
  RDS-specific behaviour — parameter groups, extension versions — is untested.

## Interface

- **Streamlit's DOM is styled by injected CSS**, which is version-sensitive. It
  is pinned in `pyproject.toml`, and if a Streamlit upgrade changes its markup
  the sheet degrades to a plainer page rather than breaking.
- **No saved views or deep links.** The selected scope and view live in session
  state, so a planner cannot send a colleague a link to a ward.
- **The map has no basemap and no extent overlay.** It shows ward boundaries
  filled by the chosen indicator. There is no street context, and the flood
  layer is not drawn as geometry because only ward summaries are published.
- **Ward-level heat is absent by design**, and the interface says so rather than
  interpolating from five grid cells.
- **No mobile layout beyond stacking.** The audience uses laptops; the sheet is
  not designed for a phone.

## API

- **Rate limiting is per task, not per deployment.** Each API task keeps its own
  token bucket, so two tasks allow twice the ceiling. A shared limiter needs
  Redis, which §8.3 defers.
- **No TLS.** The listener is HTTP; TLS is deployment configuration that is not
  built.
- **The assistant endpoint is synchronous.** A single `/ask` blocks a worker for
  1.6–3 s. That is fine at pilot concurrency and wrong at ten concurrent users.
- **`/documents/search` returns prose with no answer attached.** It is evidence
  of what a document says, and a caller can still quote it as if it were a
  measurement. The separation is enforced in the assistant, not in the API
  contract.

## Places

- **The gazetteer is compiled, not surveyed.** Place names come from a 2026
  compilation of ward place-name lists, applied to the 2020 ADM4 boundaries.
  Contiguity filters most vintage noise — a place whose wards scatter is dropped
  — but it does not prove membership. Each place records its source, and the
  answer prints the ward list it used.
- **Coverage is partial.** 444 names, not every suburb. An unknown name is
  refused; there is no fuzzy matching, because a near-miss is a wrong ward.
- **A place has no row in the mart.** The aggregate is computed at query time
  from its wards, so its citation names the place rather than a row key, and
  `explain` cannot open it.
- **Trends and climate series are not available per place**, only per
  municipality and grid cell.

## Climate series and trends

- **Ward-level climate is not published and cannot be.** ERA5 is 0.25°; five
  cells cover the metro. Any ward figure would describe which cell the ward
  falls in. The interface and the guard both refuse it, with that reason.
- **Reanalysis is not a gauge.** Daily precipitation in ERA5 is smoothed and a
  cell is an areal average, so daily extremes are understated. Nothing here is
  calibrated against SAWS or DWS observations.
- **Mann–Kendall assumes independence.** Annual series are close enough for the
  p-value to be informative, not close enough to be exact. No autocorrelation
  correction is applied; the ADR says so and a corrected method would be a new
  version, not a tweak.
- **Forty-six years is a short record for a trend**, and the rainfall and
  dry-spell slopes are not significant at p < 0.05. Reporting the slope without
  that would be the exact error this project exists to avoid.
- **Two of 52 gold items fail on model loops.** `heat-metro-2010` and
  `dry-spell-trend-metro` abort at the request ceiling: the model repeats a
  successful call instead of concluding. The tools return the right rows — both
  were checked by hand — so this is assistant behaviour, not analysis. Recorded
  rather than tuned away.
- **A larger model made it worse, not better.** `nova-lite` failed all four
  probe questions at the same budget, including two that `nova-micro` answers.
  The loops are a model-family behaviour at this prompt size, not a capacity
  problem that more parameters solve.
- **Nine indicators is where this model starts to struggle.** With a shorter
  tool description it stops looping but mis-selects flood indicators, so the
  explicit list stays and the loops are accepted. A stronger model would remove
  the trade.

## Assistant

- **The embedding model is the large object in the process.**
  `bge-base-en-v1.5` is 768-dimensional and roughly 440 MB on disk, against
  `all-MiniLM-L6-v2`'s 90 MB, so the container needs more memory and its cold
  start is longer. Query embedding stays inside the latency budget; the Fargate
  memory figure has not been measured yet.
- **Seven chunks still exceed the 512-token window** by up to two tokens, because
  the chunker tokenizes with a different model. Two tokens lost against the 141
  the previous model discarded.
- **Latency is inside target only on a faster model.** `amazon/nova-micro-v1`
  answers in 1.6-3.8 s; the free fallback takes 10-18 s. Cold-start document
  questions add ~8 s to load the embedding model. The 6 s p95 applies to a warm
  process, which is how it deploys, and that is the configuration measured.
- **Citations over-report.** They are derived from every measurement and chunk
  the run touched, not from what the prose actually used. Groundedness is
  therefore guaranteed and citation *precision* is not; a one-number answer can
  carry ten references. Precision and completeness must be scored separately in
  the evaluation, and precision will be the weaker one.
- **Cost is measured, not estimated.** $0.00019 per question on nova-micro
  against a $0.004 target. The free fallback prices at zero, which is true and
  not representative of a paid deployment.
- **Tool-selection accuracy is not measured.** Two questions were checked by
  hand; the gold set does not exist yet.
- **The request ceiling is three, not two.** Most questions finish in two; a
  model that self-corrects needs a third, and failing outright costs more than
  the extra call. `gpt-oss-20b` refused to call a tool at all; `llama-3.1-8b`
  needed three rounds and still failed.
- **Input tokens are not the latency driver.** Halving them (8,939 → 4,400)
  left latency unchanged. Output tokens and provider throughput dominate, which
  is why the answer is capped and the model is fast rather than large.
- **The guard is keyword-based.** It refuses pluvial and unmeasured-dataset
  questions before any model call. A phrasing it misses still reaches tools that
  cannot answer it, so the failure mode is a slower refusal rather than a wrong
  answer — but it can also refuse an answerable question phrased unusually.
- **One model, no tiering.** The two-request design is a single agent run; a
  small intent model and a larger synthesis model cannot be mixed within it.
- **No response cache.** Repeated questions cost the same as first ones.
- **A validation failure costs the run.** If the model returns an uncited
  answer twice, the second request is consumed and the result is an abstention.
  That is the intended trade, and it is visible in the `error` field.
- **The caveat post-check is textual.** It guarantees the words "pluvial" appear
  in a flood answer; it cannot guarantee the rest of the sentence is right.
- **Free-model availability is volatile.** `gemma-4-26b:free` and
  `ling-3.2-flash:free` both returned 429 within minutes of working; one
  catalogue id (`nemotron-3-lightning:free`) returned "not a valid model ID".
  The fallback chain exists because of this, and the served model is recorded
  per run.

## Documents (RAG)

- **One document is indexed.** The Durban Climate Action Plan 2019. Retrieval
  quality cannot be claimed from a corpus this size, and the evaluation harness
  has not run.
- **GreenBook is excluded on licence grounds.** CC BY-NC-SA 3.0 ZA is
  NonCommercial and ShareAlike; a commercial derived index cannot honour it
  without written permission from CSIR.
- **The CAP names no wards.** All 156 extracted chunks are municipal, so a
  ward-level question about the plan returns city-wide text, labelled as such.
  That is a property of the document, not a retrieval failure, and it must not
  be reported as if the plan spoke to a ward.
- **Ingestion is slow and batch-only.** Six minutes for a 6.1 MB PDF, dominated
  by Docling layout analysis and OCR. Acceptable for ten documents, never at
  query time.
- **No reranker, and no evidence that one is needed.** Fusion is reciprocal
  rank with no learned weight; that is a defensible default, not a measured
  optimum.
- **The document index is not the analytical engine.** No published number is
  derived from retrieved text, and the boundary is enforced by having two
  stores rather than one.

## Fire

- **Fire is not published.** The FIRMS client, the point-in-ward assignment and
  the density indicator are written and tested, but the archive download stopped
  at 2019 and the API key was rejected after about 570 windows. 569 cached
  payloads sit in `data/raw/firms_viirs/`; no rows are in the mart, and the
  assistant still refuses fire questions.
- **The block is unexplained.** Either the key was rotated or NASA throttled it;
  the client now retries 429/5xx with backoff, uses two workers instead of six,
  and never prints the key in an error. A retry after a pause is the next step,
  and rotating the key is the fallback.
- **The method has limits worth stating before it is used.** A detection is not
  a fire: one fire appears in several overpasses, small fires are missed, cloud
  and smoke suppress detection, and the VIIRS record starts in 2012 — not 1980
  like the climate series. A zero means no detection, not no fire.

## Flood

- **Pluvial (surface-water) flooding is not modelled.** This is the mechanism
  responsible for much of the April 2022 KwaZulu-Natal damage. Every flood row
  carries the caveat; a pluvial question must be refused, not answered with a
  riverine number (I9).
- **The 1 km raster is not a 1 km simulation.** The hydrology behind it is
  PCR-GLOBWB at 5' (~10 km). Two depth values cover 99% of wet cells in each
  riverine layer (0.466 m and 0.317 m at 100-year), because one water level is
  partitioned over a finer terrain model. Treat the product as a modelled
  extent with coarse depth classes, not a continuous depth field.
- **No cell in eThekwini exceeds 0.5 m at any return period.** The published
  threshold is therefore "any modelled inundation" rather than the 0.5 m
  default; the deviation from §10.7 is recorded in
  [ADR-010](adr/010-flood-hazard-baseline-and-coastal-null.md).
- **Coastal flooding is zero in the model, and zero is a stronger claim than
  "low".** Aqueduct v2 shows no coastal inundation for eThekwini at 10, 50 or
  100 years, nor at 2080 RCP8.5 with median sea-level rise. The same raster
  inundates Maputo Bay, so the null is not a failed download, and JICA's 2025
  Durban flood survey independently rates coastal storm surge risk as currently
  low. But the coast does flood: the 2007 surge caused damage, local sea level
  is rising 2.7 mm/year, and 0.3–1 m is projected by 2100. Absence of modelled
  inundation at 1 km is not absence of coastal risk.
- **Extent saturates while depth triples.** Wet cells go 316 → 317 → 317 while
  maximum depth goes 0.163 → 0.365 → 0.466 m between the 10- and 100-year
  events. Area-based exposure barely separates return periods; population
  exposure is flat at about 405,800. That is the source's behaviour at this
  resolution.
- **Ward exposure is highly concentrated.** Of 108 published wards, the median
  riverine area fraction at 100 years is 0.03% and 9 wards exceed 50%; the
  maximum is 83.6%. A single number for "the average ward" would describe almost
  none of them. The concentration is consistent with independent accounts: the
  April 2022 floods affected the Mlazi, Mgeni, Isipingo, Mbokodweni and
  Umhlatuzana, and the most exposed wards sit on those corridors. That is a
  placement check, not a validation of magnitude.
- **Population exposure is an upper bound.** The hazard model reports one depth
  per cell, so everyone in a wet cell is counted as exposed even where water
  would occupy part of it.
- **Two harbour wards have no riverine input.** Wards 026 and 028 sit where the
  riverine raster is nodata (the harbour); their riverine rows are withheld
  rather than published as zero, and listed in the snapshot's `withheld` field.
- **No flood defences, weirs or sluices are modelled**, and flash floods are
  poorly captured — both stated in WRI's technical note.
- **The GloFAS riverine cross-check is not implemented.** It needs CDS
  credentials, which this environment does not have. The independent check is a
  rasteriser recount of the same source: it verifies the pipeline, not the model.
- **Projections are not published.** The 2080 RCP8.5 layers are forced by GCMs
  while the baseline uses WATCH, so a difference is not a clean climate signal;
  measured for eThekwini, the three-GCM spread brackets the baseline. The
  coastal release also ships sea-level-rise percentiles 5 and 50 only, with no
  high-end case.

## Analytical

- **Heat is grid-level; exposure is ward-level.** The heat indicator is
  published for five ERA5 cells and an area-weighted municipality, not for 110
  wards: the climate data cannot support that granularity. Population exposure
  uses a 1 km surface and can be allocated to wards, so the two products have
  different spatial resolutions and must not be presented as one map.
- **Municipality heat values are a derived index, not an observation.** They are
  an area-weighted mean of integer cell counts, which is why they are fractional
  (0.223 days) and why `basis = derived`. Uncertainty bounds are the min/max
  across contributing cells, not a confidence interval.
- **Four indicators.** `hot_days_tmax_ge_35c`, `population_count_worldpop`,
  `flood_exposed_area_pct` and `flood_exposed_population`. No trends,
  projections, drought or fire.
- **Hazard, exposure and vulnerability stay separate.** Flood exposure pairs a
  hazard with a population denominator, which is why it is published. It is not
  a risk score: no vulnerability input exists, no damages are modelled, and no
  ranking is produced.
- **No independent observational validation.** The benchmark compares the mart
  to an independent recount of the same source (`scripts/independent_check.py`).
  That proves the pipeline is correct, not that ERA5 matches Durban's weather
  stations or that WorldPop matches the census.

## Acquisition

- **`make data` re-runs stages whose inputs are already cached.** The cost is
  seconds of parsing, not bandwidth. There is no per-stage skip rule, so a
  source cannot go stale unnoticed: its artifact is re-hashed against the
  catalogue every run.
- **`make data-offline` proves the cache, not the network.** It verifies
  checksums and skips the build. A green offline run says the files match the
  catalogue; it says nothing about whether the upstream URL would still serve
  them.
- **Boundary downloads are national, not subset.** The ADM4 release arrives as a
  ~150 MB GeoJSON for South Africa and is filtered to the 110 eThekwini
  features locally. There is no server-side subset for this source.
- **WorldPop is downloaded whole.** The 7.3 MB 1 km national GeoTIFF is fetched
  and clipped locally. The 100 m equivalent is 609 MB with no resume; that is
  why it is not the MVP surface.
- **Aqueduct is downloaded whole, deliberately.** Range requests work at the
  host, but GDAL's `/vsicurl` request pattern is throttled with intermittent
  403s, so a remote window read is not dependable. Six files (~410 MB) are
  fetched and clipped locally, which also gives a real checksum per file.
- **Stats SA pages are a bot challenge; files are not.** The catalogue cites the
  direct ward-product file. The HTML landing page cannot be fetched
  programmatically, so link rot would be detected by the artifact checksum, not
  by a page parser.
- **A required source with no adapter fails the run.** `worldpop` and
  `aqueduct_floods` are required because published indicators depend on them.
  `census_2022_ward_population` is active but optional: it is acquired and
  validated, yet no published indicator depends on it. `census_2022` remains
  blocked.

## Not yet built

Vulnerability indicators, projections, fire, the tool layer, the assistant, PDF
reports, and the AWS deployment are specified in `climate-resilience.md` and not
implemented. Nothing in the repository should be read as claiming otherwise.
