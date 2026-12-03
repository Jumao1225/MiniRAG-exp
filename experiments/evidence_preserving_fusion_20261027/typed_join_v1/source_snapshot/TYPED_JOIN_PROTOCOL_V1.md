# Typed source and argument joins, v1

## Material Passport

- Date: 2026-10-27; academic-research-suite / experiment-agent, local execution.
- Development motivation: the preceding frozen experiment exposed cross-object substitution and missed explicitly addressed conversations. This is post-hoc development, not an independent test.
- No business-code or existing-run edits. No remote API or model forward pass in selection/evaluation preparation.

## Fixed mechanisms

1. Preserve EventBinding v2 as a frozen proposal and Hybrid as its conservative fallback. Inspect the proposal's exact source-span witnesses, never its generated answer or grade.
2. For explicit named argument pairs (between A and B / A versus B), require every argument group in the same witness clause. Tokens shared by both groups are nondiscriminating; remaining tokens must all occur. No semantic alias is invented. For explicit conversation-participant pairs, inspect actual source speakers instead. Capitalized double-quoted names require exact normalized phrase coverage in the witness clause. If the proposed bundle lacks coverage, retain Hybrid unchanged, with reasons logged. This is a limited lexical binding check, not full entailment or global entity alignment.
3. Treat only a single explicit date attached to a conversation/discussion/chat/message/contact locator as a source address. Bare event/appointment dates, yes/no comparisons, multiple dates, invalid or ambiguous clocks are not source addresses.
4. Join source timestamp -> original document -> complete original chunks, across the existing local corpus. Exact 12/24-hour clocks are respected. Only an unambiguous source document is reserved; ambiguous/missing addresses do not override. This can expand the original retrieval pool and is disclosed separately from same-pool reranking.
5. If every addressed chunk is already present, preserve the proposed context and order exactly. Otherwise reserve all chunks of that source document if they fit; fill with the original Hybrid order within the identical per-question prompt budget and <=30 chunks. Use the same serialization and reader prompt. This intervention only repairs missing source coverage; the address date is NOT automatically the event's occurrence date.
6. Local ablations: argument gate only, source-address join only, combined. Freeze all637 selections and hashes before reading references, generated answers or ratings. Read only public query text, original contexts, source cache and frozen v2 traces during selection.
7. Scan and indexed lookup must agree. Graph indexing alone is not asserted to improve quality over an equally informed scan.

## Evaluation

- Reference recall is auxiliary, not ACC or semantic support. Keep all637 questions; mapped Single may have505 valid references, but QA denominator remains506 Single plus66 Multi and65 Null.
- Exact context/question/prompt/parameter matches may reuse prior valid answer and review receipts, with lineage. Any unseen input requires a new generation; do not score it with an old answer.
- Do not optimize this frozen version after inspecting results. Report wins, losses, ambiguous addresses, expanded-pool cases and unknown aliases.
- Remote execution, if pursued, uses a concrete prepared request count and the existing authorization/approval mechanism. This local stage sends zero requests.
