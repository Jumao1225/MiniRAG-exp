# Full LiHua evaluation protocol

This protocol is fixed before new evaluation requests. Generation inputs and
generation parameters do not depend on evaluation labels or this protocol.

Two blinded, separate review requests receive the same raw case and rubric;
disagreements require a third adjudication request. Same-model automatic scores
remain provisional AI measurements, not independently established human truth.
Old 66-question ratings are never imported as current ratings.

## ACC and Null questions

`Task ACC = count(task_verdict == correct) / denominator`. The fixed rubric has a
prospective override for the dataset's 65 Null questions: an explicit, justified
insufficient-information response consistent with the reference and containing
no invented substantive facts may receive `task_verdict=correct` together with
`support_verdict=faithful_abstention`. Missing retrieval alone does not prove an
event never occurred. On answerable Single/Multi questions, faithful abstention
is not task correct.

`faithful_abstention` is never relabeled `fully_supported`. Consequently report
both the support rates on all questions and the `answerable_only` Single+Multi
subset. `justified_abstention_rate` counts the conjunction of task correct and
faithful abstention; Null has its own denominator. The joint metric remains
correct AND fully_supported, excluding justified abstentions by definition.

Supplementary strata separate `native_graph` from retrieval `fallback`, using
each frozen context's fallback field. Cached development Multi IDs come from
the original H3 frozen input files, and are separated from the remaining 571
questions. Full637 includes previously tuned development questions and is not
an independent held-out test. Fallback performance is not evidence of native
graph traversal improvement.

Reviewers see evaluation_type, question, answer, actual Sources/Entities and
reference documents, but not method, query ID, rankings, historical scores or
peer reviews. Null reference documents are empty. Answerable reference documents
use the saved support mapping, with exact original `Time:` timestamp lookup as a
local fallback; no fuzzy references or remote lookup are added.

Summary reports all/Multi/Single/Null/answerable_only, generation and evaluation
coverage, missing jobs, invalid quotes, disagreements, and a common resolved
paired subset. Missing/unresolved full-denominator values are lower bounds,
not completed ACC. Lexical EM/F1 are auxiliary metrics on generated answers.
