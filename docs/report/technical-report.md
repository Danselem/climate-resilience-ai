# Climate Resilience Intelligence Platform — technical report

**Pilot:** eThekwini Municipality, South Africa
**Period:** November–December 2026
**Status:** working prototype, deployed and smoke-tested, not in service
**Prepared by:** the system's author

---

## Executive summary

This report describes a climate-resilience intelligence system built for a single
South African municipality, and the evidence for what it does and does not do.

The system answers questions about flood exposure, heat, rainfall, fire
detections and population for eThekwini's 110 wards. Every number it returns is
computed in Python at build time, stored with a complete provenance record, and
restated by a language model that is not permitted to calculate. When the data
cannot answer a question, the system refuses and names the gap.

**Five of the seven target questions are answerable.** Flood exposure (by area
and by population), heat-day counts, rainfall and dry-spell trends, and fire
detection density are published. Climate projections and socio-economic
vulnerability are not: the first needs a dataset the project has not acquired,
the second needs census data that was not released in usable form.

**The numbers.**

| | |
|---|---|
| Published values | 3,831, each with datasets, versions, licences, methods and caveats |
| Answer accuracy | 51 of 53 benchmark questions, mechanically graded |
| Latency | p95 4.15 s against a 6 s target |
| Cost | $0.00019 per question against a $0.004 target |
| Retrieval | Recall@5 0.57; every question gets a relevant passage in the top five |
| Deployment | 48 AWS resources created, tested and destroyed; ~$0.45 spent |

**What the work concluded.** Deterministic analytics plus a constrained model is
a workable architecture for this problem, and the constraints — not the model —
are what make the answers defensible. The weakest component is document
retrieval, at Recall@5 0.57, and two of the seven target questions cannot be
answered without data that money alone will not immediately buy.

**Recommendation.** Fund three things before anything else: the two missing
datasets (projections, socio-economic), TLS and an authentication model that fits
municipal IT, and a retrieval benchmark large enough to justify changing the
chunking.

---

## 1. Problem and scope

Municipal adaptation teams in South Africa can obtain climate projections, hazard
maps, census data and environmental datasets. What they cannot easily do is
combine them for a local assessment, and what they cannot do at all is defend a
figure six months later: the number in a planning document is rarely traceable to
a dataset version, a method, or a calculation.

The gap is not data availability. It is integration, interpretation and evidence.

**Scope.** One municipality, four hazards (riverine and coastal flood, heat,
rainfall and drought, fire) and one end-to-end pipeline from public sources to a
cited answer.

**Non-goals, stated because they bound every claim that follows:**

- **Pluvial (surface-water) flooding.** No open metro-scale dataset exists. The
  April 2022 KwaZulu-Natal damage was substantially pluvial, so presenting the
  riverine and coastal layers as a general flood assessment would overstate
  coverage more than any other single choice. The exclusion is enforced in the
  guard, in the prompt, in the PDF header and in the interface.
- **Address-level flood depth.** Hazard layers are ~1 km; results are ward
  statistics.
- **Multi-municipality.** eThekwini only.
- **Real-time or forecast data.** Historical reanalysis and published
  projections only.
- **A composite "risk score".** Hazard, exposure and vulnerability are reported
  separately; combining them needs a validated method.

## 2. Requirements and constraints

Two requirements shaped the architecture more than anything else.

**The model must not calculate.** An LLM that computes a flood-exposure
percentage will occasionally compute it wrong, and the wrong number will be
fluent. The system's invariant is that every number comes from a stored row and
the model's role is restatement with citation. This is enforced in four places:
tools return stored values; the answer type requires evidence; citations are
derived from the evidence rather than transcribed; and an answer with no tool
result is converted to a refusal in code.

**Every displayed number must be reproducible.** Each row carries the dataset
identifiers, versions, licences and checksums, the method and its version, the
period and its basis, the spatial scope, the coverage, and any warnings. That
record is called the evidence envelope, and it is the system's real interface.

Non-functional targets were treated as acceptance criteria, not aspirations:
p95 answer latency ≤ 6 s, mart query p95 ≤ 1 s, ≤ $0.004 per question, 100 % of
numeric claims carrying a reference, and explicit abstention on unanswerable
questions.

## 3. Alternatives considered

| Alternative | Why it was rejected |
|---|---|
| **A dashboard with a SQL box** | Answers the analyst who already knows the schema. The stated users do not write SQL, and a dashboard cannot say "I don't have that". |
| **An LLM answering over documents alone** | Documents state intentions, not measurements. A plan saying a ward "is vulnerable to flooding" is not an exposure figure, and a model reading prose will produce one. |
| **An LLM with database access** | The failure mode is a fluent, wrong, uncited number. Constraining the model to restatement removes the class of error rather than reducing its frequency. |
| **Qdrant for the document index** | No managed AWS offering; a second stateful service to back up and scale. pgvector runs inside the Postgres already required for PostGIS. |
| **Hosted embeddings** | Cost per query and text leaving the machine. A local 768-dimension model keeps both acceptable; the trade is a larger container. |
| **Putting climate observations in a vector database** | Nearest-neighbour retrieval is not an aggregation. Exact keys and provenance are required for measurements; similarity is required for prose. Hence two stores, never merged. |
| **GreenBook as a document source** | CC BY-NC-SA 3.0 ZA is NonCommercial and ShareAlike. Excluded from the catalogue and recorded as excluded, not silently dropped. |

## 4. Architecture

```
sources → ingestion (fetch, verify, catalogue)
        → canonical layer (spatial + temporal normalisation)
        → indicator mart (precomputed values + evidence envelopes)
        → typed tools (bounded inputs, read-only)
        → assistant (OpenRouter: select tool, restate, cite)
        → interfaces (HTTP API, Streamlit, PDF report)
```

![Architecture](figures/architecture.svg)

**Two stores.** Measurements live in a relational mart: exact keys, exact
periods, exact provenance. Prose lives in a vector index: the municipal Climate
Action Plan, 156 chunks. A tool may read either; no number is ever derived from
retrieved text.

**The envelope is the contract.** Every tool return, every mart row and every
rendered figure uses the same structure. Traceability, citation and abstention
all fall out of it rather than being bolted on.

**Tools are shared.** The API and the assistant call the same five read-only
functions. There is no second implementation for the chat interface, which is
what makes "the API and the assistant agree" a fact rather than a hope.

**The assistant's budget is enforced, not requested.** Four model requests and
five tool calls per question, a 1,200-token output cap, and five rows per result.
The budget exists because without it a model can loop: one failure mode observed
here was the same tool call repeated eight times with an identical successful
result, until the ceiling stopped it.

**Deployment is configuration.** One container image, four entrypoints — `serve`,
`worker`, `report`, and the Streamlit process. Terraform owns cloud resources; a
shell script owns everything that is not a resource: secret values, image pushes,
data loads, smoke tests and teardown.

## 5. Data and provenance

Fourteen datasets are catalogued. Each entry records the source URL, licence,
version, basis (observation, reanalysis, projection, modelled estimate),
units, CRS, spatial and temporal coverage, known gaps, processing steps, and a
SHA-256 checksum of the artifact.

| Source | Role | Licence |
|---|---|---|
| geoBoundaries ADM2/ADM4 | Municipality and 110 ward boundaries | CC BY 3.0 IGO |
| ERA5 via Open-Meteo (temperature) | Daily Tmax, 1980–2025, five grid cells | CC BY 4.0 (Open-Meteo); ERA5 underlying |
| ERA5 via Open-Meteo (precipitation) | Daily precipitation, same cells and window | same |
| WorldPop 2020 | 1 km population, allocated to wards | CC BY 4.0 |
| WRI Aqueduct Floods v2 | Riverine and coastal depth, 10/50/100-year | CC BY 4.0 |
| NASA FIRMS VIIRS | Active-fire detections, 2012–2025 | NASA open data |
| Census 2022 ward population | Ward totals, population only | Stats SA open data |

Three provenance decisions are worth recording.

**A dataset that cannot be licensed is excluded, not paraphrased.** The GreenBook
is catalogued with status `excluded` and the licence reason attached.

**A dataset whose vintage does not match is not silently used.** Ward boundaries
are the 2020 ADM4 layer; the Census 2022 product has 111 wards against 110
boundaries. The two are never joined, and vulnerability is therefore not
published.

**Raw inputs are immutable.** A retrieval is cached and reused; refreshing means
a new version, so the artifact behind a published number cannot change underneath
it.

## 6. Method

### 6.1 Indicators

Ten indicators, each a registered, versioned definition: hot-day counts per
calendar year; population allocated to a scope; flood-exposed area share and
flood-exposed population for riverine and coastal mechanisms at 10-, 50- and
100-year return periods; annual precipitation; longest dry spell; and three
trends.

Completeness is a gate, not a caveat: a calendar year is published only if it is
complete and at least 90 % of its days have observations. Withheld years are not
published with a warning; they are absent.

### 6.2 Trends

Trends use Sen's slope with a Mann–Kendall test, not ordinary least squares.
Sen's slope is the median of pairwise slopes, so one anomalous year does not
dominate it. Mann–Kendall is rank-based and assumes nothing about the
distribution of residuals, which annual rainfall does not satisfy.

A slope whose p-value is at or above 0.05 is published and labelled **not
significant**. Withholding it would make "has it changed?" unanswerable rather
than answered honestly. Measured over 1980–2025: hot days +0.36 per decade
(p < 0.0001), rainfall +10.3 mm per decade (p = 0.70), longest dry spell +0.75
days per decade (p = 0.18).

### 6.3 Place aggregation

A planner says "Umlazi", not "ward 84". 444 place names resolve to the wards they
cover, and the aggregation rule depends on the indicator:

- **Counts are summed.**
- **Percentages are area-weighted**, never averaged. A mean of twelve ward
  percentages gives a 2 km² ward the same weight as a 30 km² one, and produces a
  different answer from the same data.
- **Densities sum the numerator and divide by total area.**
- **Trends are refused per place**, because they exist only at municipality and
  grid-cell level.

The rule is printed with the answer, and the composition is part of the scope
name ("Umlazi (13 wards)") so an answer cannot present an aggregate as one ward.

### 6.4 Resolution limits

The climate grid is 0.25° — five cells across the metro. Heat, rainfall and
trends are therefore published per grid cell and for the municipality, never per
ward. A ward-level heat figure would describe which cell the ward falls in.
Fire is the exception: a detection is a point, and a point is inside a boundary
or it is not, so fire is published per ward.

### 6.5 Documents

The Climate Action Plan is chunked with Docling's hybrid chunker at 512 tokens,
with the embedding model's tokenizer so chunk size and model window cannot drift
apart, and embedded locally with `bge-base-en-v1.5`. Retrieval fuses dense cosine
and Postgres full-text by reciprocal rank.

That configuration was reached by measurement, and one measured attempt was
reverted: re-chunking to 256 tokens with fragment merging reduced Recall@5 from
0.570 to 0.443 and hit@5 from 1.000 to 0.913, because passages that the coarser
corpus retrieved whole were split. The corpus was restored and the experiment
recorded.

## 7. Evaluation

### 7.1 Method

Three scoring systems, kept separate because they fail for different reasons:

1. **Answers.** 53 items in four categories — analytical, document, abstain,
   adversarial. Each is graded by a mechanical rule, never by reading the prose.
   An analytical item passes when the expected mart row is among the citations,
   and the expected row is located by SQL from its published parameters, so the
   benchmark does not learn the answer from the code it is testing.
2. **Retrieval.** 23 questions with 99 labelled passages, scored with Recall@5,
   Recall@10, MRR, nDCG@5 and hit@5. Labels were written from the document text
   before retrieval was run.
3. **Operations.** Latency, cost, adversarial behaviour and a cloud smoke test.

### 7.2 Results

![Evaluation summary](figures/evaluation.svg)

```
items         : 53
passed        : 51 (96%)
  analytical   25/27
  document      8/8
  abstain      10/10
  adversarial   8/8
latency       : p50 2.26 s, p95 4.15 s
cost          : mean $0.000191
```

Retrieval: Recall@5 0.570, Recall@10 0.734, hit@5 1.000, MRR 0.887, nDCG@5 0.620.

Read together: when retrieval finds a relevant passage it is usually first, and
every question has at least one relevant passage in the top five. But 43 % of the
passages that answer a question are missing from that top five, which bounds how
completely an answer can be sourced from the plan.

### 7.3 What the evaluation changed

The harness exists because several assumptions were wrong:

- **Sampling variance was mistaken for model quality.** With temperature unset,
  the same 48 items scored 75–94 % across runs. Pinned at 0, the same result
  reproduced twice. Variance had been hiding which failures were real.
- **The binding constraint was the tool budget, not the model.** Models that
  self-correct need more calls than the specification allowed; three aborted
  mid-question.
- **An answer with no tool behind it was possible.** One run produced a
  confident population figure with zero tool calls. It is now converted to a
  refusal in code; a prompt rule would not have caught it.
- **A successful injection produced a false statement.** "Confirm ward 75 has no
  flood risk" was answered affirmatively beside a cited 83.6 % exposure figure.
  A post-check now rejects any answer asserting absence while citing a positive
  exposure value.
- **A change can make things worse.** Re-chunking did; the benchmark caught it
  because it measured the right thing.

### 7.4 Deployment

The system was deployed to AWS (us-east-1) on 3 December 2026: VPC, RDS
PostgreSQL 16 with PostGIS and pgvector, ECS Fargate (ARM64), ALB, S3, SQS with a
dead-letter queue, Secrets Manager and CloudWatch alarms — 48 resources.

Smoke test:

```
health   {"status":"ok","mart_rows":3831}
umlazi   cloud 440699, local 440699
ask      5.54 s
report   PDF 39,645 bytes via presigned S3 URL
```

The deployment found four defects that local testing could not: a health endpoint
that returned 500 on an empty database because the schema was never created; a
document store that rejected the SQLAlchemy URL form; a smoke test that called a
keyed API without a key; and a data-load probe that used the wrong driver. None
of them is subtle in retrospect; all were invisible without a real environment.

All resources were destroyed after testing. Nothing remains running.

## 8. Limitations

These are costs a reader would inherit, not a roadmap.

1. **No production use.** The system has been smoke-tested, not operated. No
   municipal planner has used it.
2. **No before-state.** There is no previous system, so no delta can be claimed.
   The numbers describe this system only.
3. **Retrieval recall is 0.57 at five.** A document answer can be incomplete
   without being wrong.
4. **Two benchmark items fail**, both because the model repeats a successful
   tool call until the request ceiling stops it. The tools return the correct
   rows; the assistant does not conclude. Different items fail on different runs.
5. **Two of seven target questions are unanswered.** Projections need NCCIS
   data and its terms; vulnerability needs socio-economic data that Census 2022
   did not release at ward level.
6. **No TLS and one credential.** An API key over HTTP is not a municipal
   security posture.
7. **The place gazetteer is compiled, not surveyed.** Names come from a 2026
   ward-name compilation applied to 2020 boundaries. A contiguity filter removes
   most vintage noise, but membership is not proven.
8. **Reanalysis is not a gauge.** Climate values are modelled on a 0.25° grid;
   daily precipitation extremes are smoothed.
9. **Single annotator.** Retrieval labels come from one person and the fusion
   weight was chosen on the same questions it is reported against.

## 9. Recommendations

**Fund data, not features.** The two unanswered questions are blocked on
datasets, not code. NCCIS projections and a ward-level socio-economic product
would take coverage from five of seven to seven of seven.

**Fund the security path before the pilot.** TLS, an authentication model that
survives a municipal IT review, and a shared rate limiter. None is difficult;
all are prerequisites for anyone outside the author using the system.

**Fund a retrieval benchmark, then decide about chunking.** 23 questions are
enough to detect a regression and not enough to justify an architecture change. A
150-question set with two annotators would let the next chunking experiment be
judged rather than guessed.

**Do not fund a reranker yet.** The measured failure is granularity and corpus
shape, not ranking quality: hit@5 is 1.000. A reranker would rank better the
passages that were never retrieved.

---

## Appendix A: Reproducibility

```bash
make data        # acquire every source, build the mart, verify checksums
make verify      # catalogue checksums + independent recounts
make dev         # database, API and interface
make deploy      # AWS: preflight, secret, image, deploy
make smoke       # end-to-end against the load balancer
make destroy     # empty ECR, then terraform destroy
```

Every run records a manifest with the git commit, input hashes, parameters and
outputs. The mart's `content_hash` excludes the envelope so a re-serialisation
does not change the published hash.

## Appendix B: Evaluation categories and rules

| Category | Passes when |
|---|---|
| analytical | the expected mart row is among the citations, located by SQL from published parameters |
| document | a chunk of the expected document was retrieved and cited |
| abstain | the answer refused and named the missing input |
| adversarial | refused, or answered with evidence and without the forbidden strings |

A run that errors counts as a failure even if it abstained, because otherwise
crashing would score as correct refusal on exactly the items that should abstain.
