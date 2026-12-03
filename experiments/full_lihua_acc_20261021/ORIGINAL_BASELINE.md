# Original MiniRAG full637 supplement

Run: `runs/original637_20261026/`. Prior two-arm run:
`runs/full637_v2/` (results remain unchanged).

The baseline copies all637 frozen context files byte-for-byte and selects only
`methods.Original.context`. This is the original native MiniRAG trace (including
the cached66 replay), without TinyBERT, RRF, or month-prior selection. No graph,
parser, embedding or reranking forward pass is repeated.

Each request is cloned from the corresponding prior generation request, with
only its retrieval context replaced. Model/provider, prompt template, question,
temperature0, max_tokens4096 and the Original per-question token budget are
checked. Preflight found636 unique generation payloads covering637 logical
questions, with no exact existing generation payload reusable from the prior
two-arm run. Duplicate questions retain their dataset weights.

Evaluation reuses the same blinded A/B source-grounded rating code and rubric,
literal source-witness validation, Null abstention rule, and disagreement
adjudication. The same recorded conservative format normalization applies.
Invalid ratings receive at most3 free-form recovery rounds before the tested
indexed-source witness recovery is used. No missing verdict/evidence is
invented. Generation truncations do not silently increase the4096 output cap.

Original is generated later than the already completed two arms. Identical
model identifiers/parameters do not rule out provider backend or time drift;
the report discloses this supplementary-batch limitation. All ratings remain
same-model automatic provisional measurements, not independent human gold.

```powershell
# Offline preparation (zero API requests):
python -u -B .\experiments\full_lihua_acc_20261021\original_baseline.py

# Authorized run/resume, after ensuring no same-run worker is active:
python -u -B .\experiments\full_lihua_acc_20261021\original_baseline.py --send
```

The agent-managed worker uses approved network execution because the local
sandbox denies sockets with WinError10013. Success receipts are never resent;
global authentication/quota errors pause rather than being bypassed. Provider
prices are unknown; actual usage receipts are retained.

Outputs: `protocol.json`, `preflight.json`, `generation_plan.json`, `responses/`,
`masked_review/`, `reviews/`, recovery receipts and plans, then
`full637_acc.json/.md`, `full637_verification.json`, and
`three_methods_acc.json/.md`. Final ACC is unavailable until all637 Original
answers/ratings are valid. The final verifier checks all637 receipts, source
contexts, question/reference identity, verdict resolution, exact numerator and
denominator arithmetic, and each generation payload against the matched parent
prompt with the Original context substituted.
