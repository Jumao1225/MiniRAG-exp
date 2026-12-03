## Material Passport

- Task: fresh upstream MiniRAG reproduction with the user's local Qwen and the paper's MiniLM.
- Status: prepared; current execution state is recorded in status.json.
- Source: https://github.com/HKUDS/MiniRAG.git
- Commit: e204d239421f45004852953679927fdf6733f236
- Data: 442 original LiHua-World documents and 637 questions.
- Output: index/, answers.csv, judgments.jsonl, acc.json.

The repo/ checkout is a newly downloaded official repository. No tracked upstream
source files are edited. The runner verifies all tracked file hashes before and
between stages against source_sha256.json. It runs the original Step_0_index.py
and Step_1_QA.py through runpy with their original prompts, insertion, retrieval,
storage, and QA loop. Historical experiment indexes are not reused.

adapter.py makes the model transport substitutions required by this request:
the index script's GPT-4o-mini callable and the QA script's HF callable connect
to the existing Qwen2.5-3B-Instruct FP16 GGUF API on node. The adapter reads only
Qwen credentials from the parent .env; no credentials are copied into artifacts.
The upstream hf_embed implementation executes directly, with locally cached
all-MiniLM-L6-v2 weights on CPU, including its original unmasked mean pooling.
Model/tokenizer objects are reused to avoid repeated disk loading. Client API
concurrency is 8; algorithm concurrency defaults remain unchanged.

QA retains a 512-token output cap. Index requests omit the output cap, as the
original GPT index wrapper does; LM Studio's configured default still applies.
Qwen sampling is temperature=0.7, top_p=0.8, top_k=20, repeat_penalty=1.05.
All requests, responses, finish_reason, and token usage are captured in
logs/llm_requests.jsonl, without authorization headers. Python uses UTF-8 mode.

The original cumulative re-extraction of processed documents is preserved.
This can be substantially slower than the previously repaired local version.
No automatic restart or index repair is performed. pipeline.lock prevents a
second launch, and status.json contains parent and current child PIDs.
The runner updates status every 10 seconds while the child lives; log silence
alone does not terminate the process. A failed stage prevents later stages.

Run from D:/Assey/MiniRAG:

    D:/Anaconda3/envs/minirag/python.exe -X utf8 -u experiments/upstream_qwen_20261029/run.py

The sequence is original indexing → coverage check → original QA → separate
Qwen automatic judging → source-integrity verification. acc.json is written
only after all 637 ordered question/gold pairs have nonempty, non-Error answers
and valid scores. Automatic judgments use the historical local rubric and
are explicitly labeled Qwen same-model judging. Prior diagnosis found clear
judging mistakes, so this score is provisional and is not independent accuracy.

This is a pristine upstream-code run with explicit model adapters, not a claim
of exact paper equivalence: the original index provider is substituted, the
backend is GGUF/API rather than HF, repository retrieval defaults differ from
the paper's stated budget, and the original independent scoring is unmatched.
No promise is made that this run will attain the paper's 48.75%.

## Supervision and verification

The user has subsequently authorized fault diagnosis, code repairs and safe
continuation until the full reproduction metrics are obtained. Any repair must
preserve the failed artifacts and original source, record its diff and reason,
and distinguish repaired execution from the pristine baseline. Do not edit
source already loaded by a live process. Do not change settings based on test
scores or introduce another model/provider. The qwen-minilm heartbeat checks
this run every 30 minutes and reports meaningful changes or required action.

Run healthcheck.py for true process identity/liveness, request/finish-reason
counts, document checkpoint coverage and source/adapter drift. Its receipts
are healthcheck.json and logs/healthcheck_history.jsonl. A processed status can
precede the full-doc store save while extraction runs; this alone is not a fault.

After all stages finish, run verify_results.py in an independent process. It
checks document and chunk coverage, all four 384-dimensional vector stores,
question/gold order, unique ordered judgment identities, source/data hashes and
ACC/ERR/unanswerable arithmetic. verification.json remains verified=false until
the required complete artifacts exist. This checks completeness and arithmetic;
it does not validate the Qwen judge's answer-quality decisions.

## Recovery on 2026-10-29

At about 10:57 both original processes disappeared without a Python traceback.
The root cause is unconfirmed; no matching Python application crash was found.
Before recovery, the entire index, logs, old launcher and status were copied to
repairs/20261029_abrupt_exit/. The 20 persisted full documents, their chunks,
chunk vectors and all graph source references were cross-checked. The one
premature status entry for document 21 was removed so upstream will enqueue it
again. The graph and vector files were retained byte-for-byte.

resume_data/ contains the remaining 422 documents in the original traversal
order. The external runner selects this directory through resume.json; the
original Step_0 still processes each remaining document and re-extracts all
processed chunks as before. No upstream source was changed. The launcher patch
and its registered hash are in repairs/. This is a checkpoint continuation,
with stochastic requests for the interrupted round repeated.

Windows on-demand scheduled task MiniRAG-Upstream-Qwen-20261029 now launches
launch_task.py through pythonw.exe, avoiding a visible console and reducing
dependence on the initial terminal process. It has no recurring trigger, ignores
duplicate starts, and has no automatic time limit. The separate heartbeat handles
supervision. Check the real PID and scheduled-task state before any restart.

## Network recovery on 2026-10-29 at 18:14

The resumed index exited at 14:25 with APIConnectionError after the SDK exhausted
its two immediate retries. At recovery time /v1/models again returned 200.
repairs/20261029_network_failure/ contains the untouched failure artifacts,
the adapter diff and retry validation receipt. All 58 saved documents, 59 chunks,
chunk vectors and graph source references were cross-checked. Only the premature
status entry for document 59 was rolled back. resume_data_network/ holds the
remaining 384 documents in original traversal order; graph/vector files were
retained unchanged. Upstream tracked files remain unmodified.

The external transport adapter now retries connection/time-out errors, HTTP 429
and HTTP 5xx with exponential backoff capped at 60 seconds, while permanent
errors such as HTTP 400 still propagate. It waits through service outages rather
than failing the whole extraction batch. Request-generation parameters and the
original algorithms remain unchanged. Retries are logged without credentials to
logs/transport_events.jsonl. Simulated connection failure + HTTP 503 recovery,
HTTP 400 propagation, and generation-parameter preservation passed validation.
An unavailable service can therefore leave a live task waiting; inspect retry
events and service reachability before treating a quiet log as a deadlock.

## Context-overflow recovery on 2026-10-30 at 05:19

The index exited with HTTP 400 "Context size has been exceeded" during gleaning.
The backend still reported context_length=32768 and parallel=4. Successful
responses alone do not establish the failed request's precise token requirement;
its payload was not recorded before this repair. No claim is made that input
length or output length alone caused the failure.

The failure artifacts and adapter diff are saved in
repairs/20261030_context_failure/. All 100 persisted documents, 105 chunks,
chunk vectors and graph references were validated. Only the premature status
entry for document 101 was removed. resume_data_context/ contains the remaining
342 source files in original order. Upstream tracked source remains unchanged.

Only when an INDEX request actually returns that context-overflow error, the
transport now retries exactly the same messages with max_tokens=4096, then halves
the output budget on repeated overflow, stopping below 64. Input text/history is
never deleted. Other HTTP 400 errors still propagate. QA and judging budgets
remain unchanged. This is a documented decoding adaptation for failed requests,
not a pristine-backend reproduction or score-driven tuning. Earlier completed
responses are retained. New context recovery events record the full local
messages and budgets in logs/context_recovery.jsonl; successful response records
also include request_max_tokens and finish_reason. Any length-limited index
responses must be disclosed in the final report.

Offline fault-injection validation covered unchanged messages, decreasing
budgets, preservation of QA's 512 budget, propagation of unrelated HTTP 400,
and a bounded exit when even the smallest output budget cannot fit. Future
supervision must examine actual recovery events before calling this issue fixed.


## Backend fetch failure recovery on 2026-10-30 at 11:30

The index exited with HTTP 400 "Engine protocol predict request failed: fetch failed".
This is an observed backend transport error; its underlying cause is unconfirmed.
Failure artifacts and unchanged baseline adapter are preserved in
repairs/20261030_backend_fetch_failure/. The 113 saved documents, 124 chunks,
all four vector stores and graph references passed independent checkpoint checks.
Only the premature status for document 114 was rolled back.
resume_data_backend_fetch/ holds 329 remaining documents in original traversal order;
all other index files are retained byte-for-byte.

The external adapter now treats only this observed HTTP400 fetch failure as
transient, using the existing exponential backoff capped at 60 seconds.
It preserves messages, sampling and output budgets. Other permanent HTTP400/401
errors still propagate. Offline fault injection verifies retry behavior,
unchanged requests, QA budget512, and retained context-overflow behavior.
Upstream tracked files remain unchanged. This is another checkpoint continuation;
stochastic requests from the interrupted extraction round are repeated.


## Stalled-request checkpoint recovery on 2026-10-30 at 16:00

One request exhausted five 600-second attempts while an independent 12-token
generation succeeded in 1.05 seconds. The precise root cause is unconfirmed.
The failure scene and source are preserved in repairs/20261030_stalled_request/.
All 119 documents, 130 chunks, vector matrices and graph source references were
validated. Only this experiment's client processes were stopped; the model service
was unchanged. Only the premature status for document 120 was rolled back.
The other index files are retained byte-for-byte. resume_data_stalled_request/
contains 323 remaining documents in original order. No source or generation
settings changed. Interrupted stochastic extraction requests will be repeated.


## Pending external judge row identity repair (not applied)

The unchanged 637-row source includes duplicate pairs at rows 28/75 and 29/76.
The external judge currently hashes answer content only; identical duplicate
answers can collapse 637 benchmark rows into 635 saved judgments.
repairs/pending_judge_row_identity/ contains exact staged adapter/verifier patches,
plan.json activation requirements and passing offline regression receipts.
The fixed identity includes the one-based row number, preserving every source
row and all generation/evaluation settings. Interruption/resume is tested.
Do not edit loaded source or interrupt a healthy index to activate this patch.
At the next legitimate safe checkpoint or terminal phase, preserve old files,
apply both patches, validate and register their provenance before final judging.
If old judgments exist, preserve them and perform a fresh complete 637-row pass.
This pending repair must be resolved before claiming final verification.

The staged judge repair also protects canonical record metadata from conflicting
extra fields in model JSON. Offline tests verify 637 ordered records with such
fields, as well as duplicate rows and interrupted resume. Live files remain unchanged.


## Recovery on 2026-11-05 at 23:00 PST — HTTP400 Model reloaded

The index child ended after the backend returned HTTP400 `Model reloaded.`. The parent and child were confirmed stopped. The 603-file failure snapshot is preserved under `repairs/20261106_model_reloaded/` and every file matches its SHA-256 manifest. Independent validation confirmed 226 complete documents, 227 status entries, 252 chunks, 384-dimensional chunk vectors, matching graph/vector references, and 64 already-completed documents as a contiguous prefix of the prior 280-file resume set. One status-only record for the next document had no full-doc/chunk/vector/graph output; only that entry was rolled back. The 216 unprocessed source files were copied byte-for-byte in original order to `resume_data_model_reloaded/`, with a per-file manifest, preventing duplicate re-extraction.

The external adapter now retries only the observed index-stage HTTP400 `Model reloaded` response as transient, with the same messages and sampling/cap values; other permanent HTTP400 responses still propagate. Offline fault injection passed. The staged judge fix is now applied: identity includes one-based row index and the complete answer row, with canonical metadata; offline tests passed for all 637 rows, duplicate pairs, interruption/resume and metadata spoofing. The verifier also requires ordered row indices 1..637. This does not change generation, retrieval, rubric or upstream source. `repair_receipt.json`, diffs and validation receipts record the recovery.


## Context-floor recovery on 2026-11-05 at 23:47 PST

After restart, the index again reached 226 saved documents and failed on the next extraction. The backend returned HTTP400 `Context size has been exceeded` after the existing unchanged-message retry ladder had reduced `max_tokens` to 64. The second terminal state, logs, index, resume input, and active sources are preserved in `repairs/20261106_context_overflow_resume/snapshot/`; all 1,095 copied files match the recorded SHA-256 manifest. The 226-document checkpoint still passes document/chunk/vector/undirected-graph reference checks; the sole status-only record is again the first remaining document.

A narrowly scoped external-adapter recovery change extends only the existing index context-overflow output-cap ladder from a 64-token floor to 16. It does not alter messages, sampling, parsing, algorithms, retrieval or the corpus. This is a last-resort retry; returned responses at a very small output cap can be incomplete, and will be reported as an adaptation. Offline tests must confirm unchanged messages and ordinary permanent errors before resuming.


## Recovery on 2026-11-06 — Qwen HTTP 408 Request Timeout

The index stage terminated after the remote Qwen API returned HTTP 408. The adapter previously retried connection errors, client timeouts, 429 and 5xx, but classified HTTP 408 as permanent and propagated it through the upstream extraction gather. The failed index, all logs, status, runner metadata and original adapter were copied to `repairs/20261106_http408_retry/snapshot/`; its SHA-256 manifest was checked against both the snapshot and live files before recovery.

The checkpoint contains 227 valid full documents and 253 text chunks. The 216-file resume source contains one already-complete document at position 2 and the exact 215 missing corpus documents. Two status-only markers have valid source content but no full-doc, chunk, vector or graph artifacts; both were recorded and rolled back so upstream can enqueue them. A new 215-file resume directory excludes only the fully persisted resume item and matches the exact set of missing source document IDs in source order.

The external adapter now retries HTTP 408 with the same messages, model, sampling settings and output budget using the existing exponential backoff. The retry is logged as `http_408_timeout`; other permanent HTTP 400 responses still propagate. This is a transport recovery, not an algorithm or score change. Offline fault-injection and independent checkpoint validation are recorded in this repair directory; upstream tracked files remain at commit `e204d239421f45004852953679927fdf6733f236`.


## Recovery on 2026-11-17 — exact HTTP400 `terminated` response

The upstream index stage ended after the local Qwen-compatible API returned HTTP 400 with body `{'error': 'terminated'}`. The cause of that backend response is not asserted. The failed process was confirmed stopped; the full index/log/control failure scene, including the original external adapter and request history, was copied and SHA-256 verified under `repairs/20261117_terminated_retry/snapshot/`. The upstream checkout remains at the recorded commit and tracked-file hash baseline.

The checkpoint contains 341 verified source documents, 397 text chunks, and valid 384-dimensional vector stores. Two status-only boundary items had no corresponding full-document, chunk, or vector records; both were recorded, and the graph’s one unresolved source reference maps to one of those pending documents. The resume directory is a hash-verified, original-order subset containing exactly the 101 missing source documents.

The external transport adapter now retries only this exact observed HTTP400 error during indexing, preserving messages, model, generation kwargs, and the existing exponential backoff. Other permanent HTTP400 errors still propagate. Offline fault injection confirmed payload identity and retention of the existing HTTP408, model-reloaded and backend-fetch retries. This checkpoint recovery does not modify MiniRAG algorithms or tune against scores.


## Checkpoint paused on 2026-11-17 — context limit reached

The resumed index failed on a nested HTTP400 `Context size has been exceeded` response. The external adapter exhausted its documented identical-message retry ladder down to `max_tokens=16`; the backend continued to reject that request. Failure logs, request/context-recovery records, the 341-document index checkpoint and control files are preserved and SHA-256 validated in `repairs/20261117_context_floor_failure/`. Independent checkpoint validation confirms 341 complete source documents, consistent chunks/vectors, one status-only pending document, and an exact 101-file resume set. The upstream source remains unchanged.

The run is paused for node-side action: verify the context allocation currently active for the loaded Qwen model, increase it if needed and reload the model, then resume the existing checkpoint. A previous saved service-state record lists 32768 context tokens but does not establish the current active configuration. No adapter prompt truncation or compression has been applied; changing extraction input would need explicit authorization.


### Read-only LM Studio service check (2026-11-17)

The node API responded to both the OpenAI-compatible model listing and LM Studio model listing. Qwen `qwen2.5-3b-instruct` is present but currently reports `not-loaded`; the API reports a maximum supported context length of 32768, while no active loaded context length is available. The older saved service-state file is from 2026-10-30 and does not establish current settings. No model was loaded and no generation probe was sent. Load Qwen with the intended context allocation, verify its active state, and request resume; see `repairs/20261117_context_floor_failure/node_service_diagnostic.json`.


### Resume after node model load (2026-11-17)

The read-only LM Studio model detail API reported Qwen loaded with context_length=32768 (model maximum 32768). Before resume, validation confirmed 341 complete documents, 101 exact pending source files, consistent chunks/384-dimensional vector stores, and the sole status-only record `doc-264f918839fdbd3a4a41689daca64d49` had no full-document/chunk output; its graph reference maps to that pending source. Only that status marker was rolled back to permit the original insertion path to reprocess the document. Prompt, model sampling, retrieval and upstream source were unchanged.


### Recovery 2026-11-20

Preserved verified failure snapshot; 372 documents and 439 chunks validated. Removed one status-only pending marker and prepared exact 70 missing documents in previous resume order. External adapter serializes requests (8 to 1); upstream source, prompts, sampling and existing cap ladder unchanged. Node runtime reported context 8192/parallel 6; reloaded at 32768 (server selected parallel 4). Exact failed messages succeeded: 3188 input +1546 output tokens, stop. Since input+16 was below 8192, reduced context alone does not prove cause; backend allocation/runtime state remains a hypothesis. See repair_receipt.json and probe.
