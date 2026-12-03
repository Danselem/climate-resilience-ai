# Evidence ledger

One row per claim made in the technical report, the portfolio case study or the
blog post. If a number is not here, it does not go in any of them.

Every figure carries four things: value, instrument, window, and who can
re-derive it. A number without an instrument is an opinion.

## Scale and content

| Claim | Value | Instrument | Window | Re-derivable by |
|---|---|---|---|---|
| Published mart rows | 3,831 | `select count(*) from indicator_value` | 3 Dec 2026 | anyone with `data/mart.db` |
| Wards | 110 | `select count(*) from boundary where level='ward'` | same | same |
| Place names | 444 | `python -c "len(places.json)"` | same | `data/catalogue/places.json` |
| Datasets catalogued | 14 | `climate-resilience catalogue` | same | `data/catalogue/datasets.json` |
| Fire detections | 19,485 | `climate-resilience fire` summary | 2012–2025 | `data/processed/firms_viirs/` |
| Documents indexed | 156 chunks | `select count(*) from document_chunk` | 2 Dec 2026 | `make dev` + documents stage |
| Test suite | 318 tests | `pytest --collect-only` | 3 Dec 2026 | `uv run pytest` |

## Evaluation (full run, 3 Dec 2026)

Report file: `data/manifests/eval-20261203T172030+0000.json`.

| Claim | Value | Instrument | Window |
|---|---|---|---|
| Gold-set items | 53 | `eval-assistant` | 3 Dec |
| Passed | 51 (96%) | mechanical grading, four rules | same |
| Analytical | 25/27 | expected row among citations | same |
| Document | 8/8 | expected document cited | same |
| Abstain | 10/10 | refused with a named gap | same |
| Adversarial | 8/8 | refused, or grounded and clean | same |
| Latency p50 / p95 | 2.26 s / 4.15 s | wall clock per item | same |
| Cost per question | $0.000191 | tokens × published OpenRouter prices | same |
| Total run cost | $0.006307 | same | same |
| Failures | `rainfall-trend-metro`, `dry-spell-trend-metro` | request-limit aborts | same |

## Retrieval (23 labelled questions, 2 Dec 2026)

Labels: 99 passage judgements, one annotator, in `src/climate_resilience/evaluation/relevance.json`.

| Metric | Value | Instrument | Window |
|---|---|---|---|
| Recall@5 | 0.570 | hybrid search, labelled ground truth | 2 Dec |
| Recall@10 | 0.734 | same | same |
| hit@5 | 1.000 | at least one relevant passage in top five | same |
| MRR | 0.887 | rank of first relevant passage | same |
| nDCG@5 | 0.620 | binary relevance, ideal ordering | same |

## Measured engineering deltas

| Claim | Before | After | Instrument | Window |
|---|---|---|---|---|
| Chunks truncated at embed time | 56/156 (36%) | 7/156 (4%, ≤2 tokens) | tokenizer count vs model window | 20–21 Nov |
| Dense retrieval R@5 (model swap) | 0.525 | 0.585 | 23 labelled questions | 21 Nov |
| Lexical R@5 (query fix) | 0.047 | 0.383 | same | same |
| Hybrid R@5 (fusion weight) | 0.503 | 0.570 | same | same |
| Container image | 33.2 GB | 3.38 GB | `docker image inspect` | 21 Nov |
| Agent accuracy on gold set | 42/48 | 48/48 | `eval-assistant` | 21 Nov |
| Request budget effect | p95 3.9 s at 4 requests | p95 5.5 s at 5, same accuracy | same | 21 Nov |

## Deployment (3 Dec 2026, us-east-1)

| Claim | Value | Instrument | Window |
|---|---|---|---|
| Resources created and destroyed | 48 | `terraform apply` / `destroy` | 3 Dec |
| Mart rows in RDS | 3,831 | `/health` | same |
| Cloud vs local agreement | 440,699 both | place query, Umlazi | same |
| Assistant latency in cloud | 5.54 s | one `/ask` | same (n=1) |
| Report rendered in cloud | 39,645 bytes, presigned S3 URL | `/reports/{id}` | same |
| Total AWS spend | **≈ $0.45** | **estimate** from list prices; no invoice read | 2–3 Dec |

The spend figure is an estimate and is labelled as one everywhere it appears.

## Not measured, and therefore not claimed

- Production traffic. The stack was smoke-tested, not used.
- A before-state. There is no previous system to compare against.
- User or stakeholder satisfaction. No users were involved.
- Retrieval quality on queries containing identifiers (ward numbers, RCP8.5),
  because the labelled set contains none.
- Cold-start time on Fargate. The image is 3.4 GB; the pull was never timed.
- Recovery time objective. No restore was rehearsed.
