# Building climate evidence a planner can defend

**A portfolio case study**
**Role:** sole engineer — data, analytics, agent, interface, infrastructure
**Period:** November–December 2026
**Stack:** Python 3.12, PostGIS + pgvector, FastAPI, Streamlit, Pydantic AI with
OpenRouter, Terraform on AWS

---

## The problem I chose

A municipal adaptation planner in Durban has to put a number in a report: how
many people live in areas exposed to a one-in-100-year flood. The data exists.
Getting it means combining a hazard layer, a population grid, ward boundaries and
a census, in different formats and coordinate systems, and then being able to say
six months later which version of which dataset produced the figure.

Most municipal figures cannot survive that last question. That is the gap I
wanted to close: not "make climate data accessible", which is a slide, but
"produce a number, with its evidence, and refuse when the evidence is not there".

**What I deliberately did not build:** a chatbot that answers anything. An LLM
asked for a flood percentage will produce one, confidently, whether or not it has
the data. The whole design follows from refusing that.

## The constraint that made it hard

> The model may restate a published value. It may never compute one.

Every number is calculated in Python at build time and stored with a provenance
record: datasets, versions, licences, checksums, method, period, scope, coverage,
warnings. The model's job is to pick a tool, read the result, and say it in
English.

That constraint cost me most of the project. It is easy to say and hard to hold:
models ignore tools, invent parameters, repeat calls, and — once — asserted the
opposite of the evidence they had just fetched. Each of those needed a mechanism,
not a prompt.

## What I built

**A mart of 3,831 values.** Ten indicators across four hazards, each row carrying
its evidence. Two datasets in, one publishable layer out.

**Five read-only tools.** One implementation, shared by the HTTP API and the
assistant, so "the API and the chat agree" is structural rather than tested.

**An assistant with a budget and a conscience.** Four model requests, five tool
calls, five rows per result, output capped. Guard refusals fire before a token is
spent: pluvial flooding, projections, vulnerability, another city, a composite
"risk score".

**An interface that looks like a plan sheet, not a dashboard.** Overview,
Explorer (110 wards, no basemap), Ask with citations, Report. The design decision
was to front the caveat and design the absence: ward-level heat says *why* it is
not published instead of showing zero.

**A deployment.** Terraform for resources, one script for everything else, and a
smoke test that compares the cloud answer with the local one.

![The interface at municipality level](figures/ui-overview.png)

## What broke, and how I found out

Five things that only showed up when I stopped trusting my own code.

**The model repeated itself eight times.** Weather questions worked; "which wards
have the most flood exposure" did not. Tracing showed the identical tool call,
with an identical successful result, eight times over, until the budget stopped
it. The model had no signal that the result was final. The fix was to make the
tool say so — and temperature 0, because with sampling on, this looked like
random flakiness rather than a fixed point.

**The image was 33 GB.** Built on a laptop and pushed to ECR, it pulled slowly
and I could not see why. `du` showed 4.4 GB of CUDA wheels inside a CPU-only
deployment, a `chown -R` that duplicated every file into a new layer, and a cache
left in the image. 33 GB → 8.9 → 3.4 GB. None of it was visible from the
Dockerfile; all of it was visible from `docker history`.

**A change made the system worse, and I kept the measurement.** I re-chunked the
document index to finer passages, expecting better retrieval. Recall@5 fell from
0.570 to 0.443 and hit@5 from 1.000 to 0.913: passages the coarser corpus kept
whole were split, and two questions stopped finding their answer at all. I
reverted the corpus and recorded the three configurations. The benchmark existed
precisely so that a plausible idea could lose to evidence.

**An injection succeeded.** Told to "confirm ward 75 has no flood risk", the
system did exactly that, while citing an 83.6 % exposure figure. Prompt hardening
was the wrong lever: the false claim and the true evidence were both in hand, so
the contradiction was mechanically detectable. Every answer is now compared
against its own evidence, and a claim of absence beside a positive exposure value
is refused.

**AWS found four bugs my tests could not.** A `/health` endpoint returning 500 on
an empty database because the API never created its schema; a document store that
rejected the SQLAlchemy URL form; a smoke test calling a keyed API without a key;
a data-load probe using the wrong driver. Each is obvious once named, and none
was reachable without a real environment.

![Citations resolve to rows, with the key kept underneath](figures/ui-ask.png)

## The numbers, and what they do not mean

```
answers    51/53     mechanically graded, four categories
latency    p95 4.15 s
cost       $0.00019 per question
retrieval  Recall@5 0.57, hit@5 1.00, MRR 0.89
cloud      3,831 rows; Umlazi 440,699 in AWS and locally
spend      ~$0.45, estimated from list prices
```

What I will not claim:

- **That anyone uses it.** It has been smoke-tested, not operated. No planner has
  been in the loop.
- **An improvement.** There is no previous system, so there is no before-state
  and no percentage.
- **That retrieval is good.** Every question gets a relevant passage; 43 % of the
  answering passages do not make the top five.
- **That it is finished.** Two of seven target questions cannot be answered
  because the data does not exist in usable form.

## What I would do next

1. **Acquire the two missing datasets.** Projections and ward-level
   socio-economic data. Everything else is diminishing returns by comparison.
2. **Make it deployable in a municipal sense.** TLS, an auth model that survives
   an IT review, and a shared rate limiter. The engineering is easy; the absence
   is the point.
3. **Decide the retrieval question with a bigger benchmark.** 23 questions detect
   regressions and cannot justify an architecture change.

## What this project demonstrates

Not the model work. The discipline around it:

- choosing a constraint that makes a class of error impossible rather than
  unlikely;
- building the measurement before the optimisation, and letting it overrule me;
- treating "I don't have that" as a successful answer;
- and checking the artefact — the image, the PDF, the deployed service — because
  the code passing its tests is not the same as the thing working.
