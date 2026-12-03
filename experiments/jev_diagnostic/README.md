# Jev cached-evidence diagnostic

This first stage reuses the frozen Multi66 candidate pool and historical B1
selection. It performs no retrieval, generation, or network requests. It is a
candidate diagnostic, not an implemented B3 hop controller. Jev transport is
pending the actual API/local inference contract; no generic LLM is called Jev.

Run from the repository root (Python standard library only):

```powershell
python experiments/jev_diagnostic/diagnose.py prepare
# Optional small pilot, using a separate output directory:
python experiments/jev_diagnostic/diagnose.py --run experiments/jev_diagnostic/runs/pilot prepare --qids 0,3,36 --top-k 40
python experiments/jev_diagnostic/diagnose.py summarize --decisions decisions.jsonl
```

Default preparation covers all 66 Multi questions. Each question includes the
top 60 cached TinyBERT candidates plus all frozen B1 selections. Full evidence
text is retained; top-k limits the diagnostic pool, not final context tokens.
Existing plans cannot be overwritten. The plan records source hashes and input
hashes. requests.jsonl hides Gold, baseline selection, and ranking metadata.

Decision interchange format (one JSON object per line):

```json
{"job_id":"COPY_FROM_REQUEST","payload_sha256":"COPY_FROM_REQUEST","verdict":"insufficient","reason":"Explain the supported relation or missing fact"}
```

Allowed verdicts: support, contradiction, insufficient. Support means evidence
supports a necessary fact/bridge relevant to the question, not that the passage
alone answers the entire question. Insufficient is not false or contradictory.
The eventual judge adapter must preserve that distinction. A genuine hop-level
experiment additionally needs explicit subgoals and validated preceding facts.

summarize accepts partial results and reports missing jobs explicitly. It rejects
duplicate/unknown IDs, mismatched input hashes, invalid labels, and empty reasons.
review_queue.json contains potentially rejected B1 evidence and potentially
useful unselected evidence. These are predictions requiring source review, not
measured false rejections or recovered Gold. No answer accuracy, final context
budget compliance, or complete evidence-chain coverage is inferred here.

The cached B1 selection is the earlier 66-question diagnostic run. Do not mix its
historical answer labels with full637 automatic-review labels. No historical
results are modified. API costs, usage, latency and final answer evaluation must
be added when a real model adapter and subsequent experiment are implemented.
