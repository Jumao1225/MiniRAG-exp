# Source-scope experiment v1

## Material Passport

- Date: 2026-10-27; academic-research-suite / experiment-agent, experiment execution.
- Motivation: previous development cases show correct evidence can be retrieved while answers mix another source/date. Post-hoc development; no independent test-set claim.
- No business code, previous contexts, answers, ratings, model or vector cache is modified.

## Frozen selection and arms

Apply the existing typed source-address parser to all637 public queries. Intervene only when the address points to one original document, every chunk of that document is already in the current TypedJoin context, and the complete scoped document fits the original prompt cap Bq and <=30 chunks. Ambiguous addresses and event comparisons keep their existing cross-source context.

- Current: exact current TypedJoin context, including original graph prefix and all selected chunks.
- DocScope: retain original graph prefix exactly; Sources contain only the complete addressed document.
- StrictScope: Sources equal DocScope; remove the original aggregated graph prefix because its per-claim source alignment is not available. No replacement facts or reader instructions are invented.

All637 selections are sealed before reference/answer/rating access. Selection uses only public questions, cached source documents/chunks and frozen current contexts. This is a restriction test, not another retrieval expansion. Exact target-document coverage is identical across arms on the intervention cohort.

## Generation and evaluation controls

- Fresh generation in ALL THREE arms on every intervention question, including Current. Stable seeded randomization keeps each question's three requests adjacent. Same model/provider, prompt template, temperature=0 and max_tokens=4096.
- Outside the cohort, all three arms reuse the exact current input, answer and valid rating. Full denominator remains637 per arm; also report intervention-cohort metrics.
- Re-review ALL intervention answers in one new masked namespace, including baseline answers. Prior ratings for them must not be reused, even if the new answer is text-identical. Two separate same-model requests plus disagreement adjudication, unchanged source rubric and strict decoder. These are provisional automatic labels, not independent model-family/human gold.
- Prospective initial output format: indexed original source spans with an enumerated schema, max_tokens=8192 for both reviewer roles and all arms. IDs are decoded by the unchanged indexed_witnesses.py. Canonical review jobs remain bookkeeping keys; initial indexed requests and recovery lineage are recorded explicitly.
- Initial indexed request counts as indexed round1. At most3 indexed-format requests per invalid canonical review, followed by at most2 existing validation-format recovery requests. First valid grade is retained; never resample valid grades. Transport retries are bounded; authentication/quota failures stop globally.
- Historical569/637 is reported separately from the freshly regenerated/reviewed Current control. Within-round contrasts are primary; baseline drift is not an algorithm gain.

## Interpretation limits

Equal upper prompt budget does not mean equal actual length: scoping shortens context. No length-matched placebo control, so do not attribute all effects uniquely to provenance rather than reduced context length. DocScope versus StrictScope additionally distinguishes raw-source filtering from removal of aggregated graph text, but graph removal also shortens input.

This cohort concerns explicitly addressed single conversations. Results cannot justify removing cross-source evidence from multi-hop questions. Do not tune this version after results, cherry-pick cases, or replace missing grades with inferred scores.
