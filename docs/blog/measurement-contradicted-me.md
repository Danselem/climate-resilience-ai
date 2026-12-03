# The day my benchmark told me I was wrong

I spent a day making the document retrieval worse, measuring it, and putting it
back.

That is not the interesting part. The interesting part is that I had a good
reason for the change, and the benchmark was the only thing that could tell me
the reason was wrong.

## It refused, and that was the feature

The system I built answers questions about climate risk for one South African
municipality. Ask it how many people live in a flood-exposed ward and it gives a
number, with the dataset, the method and the period it came from. Ask it something
the data cannot answer — how many are exposed to *pluvial* flooding, say — and it
says so.

The refusal is the product. A language model asked for a flood percentage will
produce one whether or not it has the data; it has no idea which is which. So the
architecture is deliberately unambitious: every number is computed in Python,
stored with its provenance, and the model's only job is to pick a tool and
restate what came back. It may not calculate. When it has no tool result, it must
refuse, and that rule is enforced in code rather than in a prompt, because a
prompt is a suggestion.

That constraint cost me most of the project, and most of the interesting failures
came from holding it.

## Temperature zero turned a flaky bug into a reproducible one

Six of my 48 test questions failed, and the failures moved between runs. My first
conclusion was "the model is flaky", which is not a diagnosis.

The model settings never pinned temperature. Once I set it to zero, the same six
questions failed every time, in the same way, and the trace showed why: the model
was calling the *same* tool, with the *same* arguments, getting the *same*
successful result, eight times in a row, until the request budget stopped it.

It was not confused. Nothing in the result told it that the result was final.
With sampling on, that behaviour surfaced intermittently and looked like luck.
With sampling off, it was a fixed point: same prompt, same output, forever.

The fix was two lines — the tool now says the ranking is complete and names
itself: "do not call rank_scopes again with the same arguments; answer now". I
tried a softer phrasing first. The model ignored it and repeated the call seven
times, so the wording names the tool.

## The image was 33 GB

The container ran fine locally, so I did not look at it. When I finally did, `du`
inside it showed 4.4 GB of NVIDIA CUDA libraries in a deployment that will never
see a GPU, a `chown -R` that had duplicated every file into a new layer, and a
2 GB build cache left behind.

33 GB to 8.9 GB by dropping the CUDA wheels, then to 3.4 GB by copying files with
`--chown` and building without a cache. The container now takes minutes to pull
rather than an afternoon.

There is a lesson about Docker layering in there, but the one I keep is different:
the tests passed the whole time. The artefact was wrong, and nothing in the test
suite could see it.

## The change that made things worse

Document retrieval was my weakest measured component: Recall@5 of 0.57. Half the
passages that answer a question were not in the top five. The obvious
explanation was that my chunks were too big — a retrieved chunk was a section,
when a passage would be better.

So I re-chunked at half the size, merged the tiny layout fragments into their
neighbours, and re-ran the 23 labelled questions.

Recall@5 fell to 0.44. The share of questions with at least one relevant passage
in the top five fell from 100 % to 91 %. Two questions stopped finding their
answer entirely: one about the plan's targets, one about city statistics. Both
are answered by a small block of adjacent facts that the coarser corpus had kept
together.

I tried the compromise — keep the chunk size, merge only the fragments — and that
was worse too, though less so.

The corpus is back to where it was. The experiment lives in an architecture
decision record with three configurations and the reason each lost. The
conclusion is not "small chunks are bad"; it is that for this corpus, the failure
mode is questions whose answer is a small block of facts, and chunk size does not
address that.

## I had to build the baseline before I could trust the result

Before reverting, I did one more thing, because I did not trust the comparison.

My labels had been transferred from the old corpus to the new one by text
overlap. That could have produced the regression on its own — a smaller chunk is
less likely to contain a whole labelled passage, so it scores as a miss even when
it is the right text.

So I rebuilt the old corpus in a scratch table, re-embedded it with the same
model, and re-ran the old questions. It reproduced the old numbers exactly. Then
I scored the new corpus at the *old* passage granularity: still a drop. The
retrieval really had got worse.

That is the whole discipline in one step: if a measurement contradicts a change
you like, check the measurement before you believe it — and then believe it.

## What AWS found that the tests could not

Deploying to a real account found four bugs in an afternoon:

- the health endpoint returned 500 on an empty database, because the API had
  never created its schema — so the load balancer failed every task;
- the document store rejected the SQLAlchemy URL form, so indexing failed at the
  last stage;
- the smoke test called a keyed API without a key;
- the data-load probe used the wrong database driver.

Every one is obvious in retrospect. None was reachable from a green test suite,
because a test suite runs in the environment you wrote it in.

The deployment was also where a security mistake surfaced: the active-fire API
put its key in the URL path, and an error message printed the full URL. That is a
credential in a log file. The fix is small — redact a supplied secret from any
error — but I only found it because a request failed.

## What is still wrong

The honest list, because a system that claims no limitations is claiming
something else:

- **Recall@5 is 0.57.** Answers sourced from documents can be incomplete.
- **Two of 53 benchmark questions fail** on the loop that the completion message
  mostly fixed. Different ones on different runs.
- **Two of seven target questions have no answer.** One needs projections I have
  not acquired; the other needs socio-economic census data that was not released
  at ward level.
- **No TLS.** An API key over HTTP is not a municipal security posture.
- **No users.** It has been smoke-tested, not operated.

## What I would tell someone starting the same thing

Build the measurement before the feature. Not a dashboard of metrics — a
benchmark that can fail, with labels you wrote yourself before you saw what your
system returned. Mine cost a day and paid for itself twice: it caught a
regression I had argued for, and it stopped me from tuning a system that was
already at its ceiling.

And check the artefact, not just the code. The 33 GB image, the report with two
"Rainfall" rows, the health check that failed only on an empty database — every
one of those passed the tests.
