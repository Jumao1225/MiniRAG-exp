# Full LiHua provisional automatic evaluation

SAME-MODEL AUTOMATIC PROVISIONAL: separate blinded review requests do not establish independent model-family or human evaluation. No previous 66-question ratings are reused.

Full-denominator values are lower bounds until every planned answer is resolved.

|Subset|Method|Resolved/Planned|ACC (resolved)|Fully supported (resolved)|Joint (resolved)|
|---|---|---:|---:|---:|---:|
|all|Hybrid|637/637|89.01%|84.14%|81.48%|
|all|TypedJoin|637/637|89.32%|84.46%|81.95%|
|Multi|Hybrid|66/66|87.88%|89.39%|84.85%|
|Multi|TypedJoin|66/66|90.91%|93.94%|89.39%|
|Single|Hybrid|506/506|89.33%|91.30%|88.54%|
|Single|TypedJoin|506/506|89.33%|91.11%|88.54%|
|Null|Hybrid|65/65|87.69%|23.08%|23.08%|
|Null|TypedJoin|65/65|87.69%|23.08%|23.08%|
|answerable_only|Hybrid|572/572|89.16%|91.08%|88.11%|
|answerable_only|TypedJoin|572/572|89.51%|91.43%|88.64%|
|native_graph|Hybrid|637/637|89.01%|84.14%|81.48%|
|native_graph|TypedJoin|637/637|89.32%|84.46%|81.95%|
|fallback|Hybrid|0/0|N/A|N/A|N/A|
|fallback|TypedJoin|0/0|N/A|N/A|N/A|
|cached_development_Multi66|Hybrid|66/66|87.88%|89.39%|84.85%|
|cached_development_Multi66|TypedJoin|66/66|90.91%|93.94%|89.39%|
|remaining571|Hybrid|571/571|89.14%|83.54%|81.09%|
|remaining571|TypedJoin|571/571|89.14%|83.36%|81.09%|

Unique disagreements: 107; unresolved: 0.
Invalid review receipts: 0. Paired resolved queries: 637.

See evaluation_summary.json for full denominators, missing jobs, lexical metrics and paired subsets.
