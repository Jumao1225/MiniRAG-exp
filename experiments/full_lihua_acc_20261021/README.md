# Full637 paired ACC and evidence-support comparison

The default experiment covers all637 LiHua questions: Multi66, Single506, Null65.
It compares frozen TinyBERT and Hybrid (RRF k10/lambda1 plus explicit month prior)
contexts, with the same per-question original o200k prompt cap, <=30 complete
chunks, identical Entities prefix, generation model, template and parameters.
Generation is fresh for both conditions in randomized nearby pairs; identical
payloads within this run reuse one receipt. Historical answers/ratings are not reused.

## Run in PowerShell

```powershell
Set-Location 'D:\Assey\MiniRAG'
# Local preflight only: no provider calls.
& '.\experiments\full_lihua_acc_20261021\run_full.ps1' -RunName full637_v2
# Explicit remote execution of the full staged experiment.
& '.\experiments\full_lihua_acc_20261021\run_full.ps1' -RunName full637_v2 -Send
```

If PowerShell policy prevents the wrapper, use Python directly:

```powershell
$py = 'D:/Anaconda3/envs/minirag/python.exe'
$script = 'experiments/full_lihua_acc_20261021/experiment.py'
& $py -B $script prepare --run full637_v2
& $py -B $script parse --run full637_v2 --send
& $py -B $script retrieve --run full637_v2
& $py -B $script plan-generate --run full637_v2
& $py -B $script generate --run full637_v2 --send
& $py -B $script plan-review --run full637_v2
& $py -B $script review --run full637_v2 --send
& $py -B $script summarize --run full637_v2
& $py -B $script adjudicate --run full637_v2 --send
& $py -B $script summarize --run full637_v2
& $py -B $script status --run full637_v2
```

Run the next stage only if the previous exits successfully. Failed/uncertain
requests and output truncations stop dispatch; they are not automatically retried.
Successful hashed receipts resume without duplicate requests. HTTP403 quota
denials stop; no service or model switching occurs.

## Local versus remote stages

Prepare, retrieve, plan-generate, plan-review, summarize and status do not call a
provider. The new571 retrieval preparations run BGE-M3 and TinyBERT locally on CPU;
existing66 candidates/scores reproduce the prior frozen selections. All models
load with local_files_only/offline settings. Missing retrieval hits retain the
question with an explicit fallback/empty context and are reported separately.

Parse/generate/review/adjudicate dispatch only with `--send`, to the .env service
fixed at https://apihub.agnes-ai.com/v1 and agnes-2.5-flash. Generation parameters:
temperature0, max_tokens4096. The initial plan has571 new parser requests, <=1274
logical generation requests, <=2548 double-review requests; adjudications add up
to1274 further logical calls. Exact unique counts are computed from frozen
payloads. Prices are unknown; no monetary estimate is asserted.

## Outputs and interpretation

`runs/full637_v2/contexts/`: frozen complete actual inputs and selected chunk IDs.
`generation_plan.json`: paired generation payloads, hashes and token estimates.
`responses/`, `reviews/`, `attempts/`: all requests, usage, timings and receipts.
`evaluation_summary.md/.json`: all637 plus Multi/Single/Null, answerable-only,
native-graph/fallback, prior development66/remaining571, and paired resolved groups.
Report ACC, fully-supported rate, joint rate, justified Null abstention, coverage,
missing outputs and unresolved disagreements. Do not report incomplete lower-bound
numbers as completed ACC.

Reviewers A/B are method-masked separate requests; disagreements require a third
source-grounded request. Source IDs and literal witness spans are validated.
They are still the same requested model identifier as generation: automatic
provisional scores, not independent-family or human ground truth. The existing
source-refutable same-model errors remain a material limitation. Full-support
labels never merge faithful abstentions. Null has a prospective correct-abstention
ACC rule; answerable Single/Multi abstentions do not count correct.

The original66 Multi were used to select the hybrid parameters; their scores are
development-set results. The remaining571 are a within-dataset extension, not an
independent benchmark. This runner does not establish SOTA or independent generalization.

No baseline index, business code or historical experiment output is overwritten.

## Current recovery policy (2026-10-22; supersedes older recovery notes below)

### Finish the full637 ACC, without regenerating answers

```powershell
& '.\experiments\full_lihua_acc_20261021\finish_full_acc.ps1' -RunName full637_v2 -Send
```

Omit `-Send` to prepare locally. This records a uniform, method-blind format
recovery policy and retains the pre-recovery summaries. Same-source quote
typography/whitespace and unambiguous field spelling can be recovered locally;
no verdict or source ID is invented. Remaining invalid/missing A/B and
adjudication ratings receive separate source-grounded requests, saved in
`review_repairs/`, with original-to-repair bindings in `review_repair_index.json`.
The recovery prompt retains the model and verdict rubric, adds explicit format
instructions, and raises the completion cap to 8192. This procedural change
must be disclosed alongside the same-model automatic-evaluation limitation.

Up to three recovery rounds per original rating and three dispatch passes per
invocation are permitted; HTTP429/authentication and transport policies remain
active. Re-running the command skips valid original/recovered ratings and
resumes missing jobs. API pricing is unknown; recovery requests/retries may
incur charges. Newly resolved disagreements may add adjudication requests.
Per-question dispatch incompleteness now continues into the next bounded pass;
global authentication, model mismatch and persistent HTTP429 still pause. A
recorded truncated repair consumes a recovery round and receives a new payload
with an increased completion ceiling, capped at 16384; connection failures
reuse the existing payload instead. Original and successful receipts remain
unchanged. Exhausted recovery rounds are reported rather than counted as valid
scores or retried forever.

`full637_acc.md/.json` expose final scores only when all 1274 logical answers
(637 per method) have valid resolved ratings. Otherwise the report is
INCOMPLETE with `final_scores: null`. `evaluation_summary.json` still retains
partial-data diagnostics, which must not be reported as full637 ACC. Contexts,
answers, baseline business code and original review receipts are preserved.

Offline receipt diagnostics:

```powershell
python -B .\experiments\full_lihua_acc_20261021\audit_review_receipts.py --run .\experiments\full_lihua_acc_20261021\runs\full637_v2
```

This writes `review_receipt_audit.json/.md` with original-valid, representation
recovery candidates, unresolved reviews and missing receipts. Candidate recovery
permits only unambiguous field spelling/wrappers and typography/whitespace quote
alignment within the originally cited source. No verdict, source ID or missing
evidence is inferred. Candidates are diagnostic only and are NOT used by the
evaluation summary. Summary terminal output is compact; full errors remain in
`evaluation_summary.json`.

2026-10-25 review parser recovery accepts an unambiguous singleton list wrapper
around one rating and rejects other non-object shapes as invalid reviews. All
source ID and literal quote checks remain active. A recorded
`adjudication_token_overrides.json` can map an original adjudication payload hash
to a 4096/8192 completion cap for explicit truncation recovery. Summarization
rebuilds only that request with its new cap and consistently resolves its new
receipt hash on later runs. Historical plans and receipts remain preserved;
already returned adjudications keep their original payloads and are skipped.

```powershell
& '.\experiments\full_lihua_acc_20261021\run_full.ps1' -RunName full637_v2 -UpgradeRun -Send
```

The wrapper defaults to two empty-response retries, two transport/5xx retries,
two HTTP429 cooldown retries, and at least 12 seconds between request starts.
HTTP429 respects Retry-After (seconds or HTTP date), otherwise waits 60/120
seconds and increases request spacing. Persistent 429, explicit exhausted
balance/quota, authentication failure and provider model mismatch pause the batch.

Failed receipts from a previous invocation no longer block dispatch. Each
explicit `-Send` invocation starts a fresh bounded retry allowance; it can incur
new charges. Successful payloads are skipped and all old attempts are archived.
An interrupted `started` receipt is uncertain and is deferred for inspection,
while other jobs continue. Truncation and local schema failures are deferred
without changing frozen payloads. Other question-level failures are recorded
and the remaining questions continue. At the end, any missing result makes the
stage exit incomplete, preventing downstream full-data generation/evaluation.
Resume with the same command to process only remaining failed requests.

The current failure list is `runs/<run>/failures/<plan_name>.json`, updated on
failures and at stage completion. An incomplete stage is never reported as a
complete ACC result. Use `-RequestInterval 20` for slower requests or
`-RateRetries 0` to pause immediately on HTTP429. Omit `-Send` for local preflight.

### Resume after an empty provider response

```powershell
& '.\experiments\full_lihua_acc_20261021\run_full.ps1' -RunName full637_v2 -UpgradeRun -EmptyRetries 2 -Send
```

`-UpgradeRun` preserves the previous protocol and plan snapshots, verifies all
non-runner inputs and local models, and updates only the runner fingerprint and
plan binding. Successful responses and request payloads remain unchanged.
`-EmptyRetries 2` permits at most two extra requests per payload across resumes
for explicit empty text responses, with a 30-second delay. Extra attempts can
incur provider charges. Prior attempts are retained in `attempt_history/`;
HTTP errors, timeouts and other uncertain failures still stop the run.
Omit `-Send` for a local preflight without remote requests.

2026-10-21 parser recovery: Q161 exhausted all 512 output tokens on reasoning
in three attempts (`finish_reason=length`, zero text tokens). The recorded
`expand-parser-budget` migration raises only unfinished parsing jobs to 4096;
successful parser receipts remain at their original settings. Old plans and
old/new payload hash mappings are preserved in `protocol_history/`. This is a
mixed-budget parser recovery, not a uniform rerun of all queries. Both retrieval
arms still share each question's parser output. Truncation is now distinguished
from empty responses and never automatically retried as an empty response.

Transport recovery: `-NetworkRetries 2` explicitly permits bounded retries for
timeouts and recognized connection loss (30/60-second backoff). It also permits
resuming a matching failed receipt within the same total attempt limit. Requests
may already have reached the provider, so duplicate charges are possible. HTTP
errors, truncation, schema failures and model mismatches are not covered. Errors
are now printed with question ID and the underlying cause. Successful requests
are skipped, and every retry retains the preceding receipt.
