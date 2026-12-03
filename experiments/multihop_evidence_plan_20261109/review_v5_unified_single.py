"""Re-run source/citation review one answer per request after finding batch leakage."""
from evaluate import read,sha,write
from selector_v5_unified import OUT,SUPPORT,auto,score_cases,summarize
from adjudicate_v5_unified import inputs

PROMPT=SUPPORT+"""
Exactly one item is supplied. Grade its factual content and its citations separately.
A wrong or absent Reader citation never by itself makes context support false: look
elsewhere in this same input for the claim. A misleadingly specific statement, false
attribution, or wrong actor can make support false, even if the core answer is correct.
For witnesses, use short uninterrupted substrings that appear in the body of the exact
block you identify. Avoid adding attribution or changing tense inside quotations.
"""
auto.OUT=OUT
cases,plan,replies,cr,_=inputs()
packets={}
for q,arms in plan.items():
 for a,k in arms.items():
  packets[k]=dict(question=cases[q]['question'],response=replies[k]['output'],
                  context=cases[q]['arms'][a]['context'])
auto.frozen(OUT/'single_review_protocol.json',dict(prompt=PROMPT,cap=3000,
    prior_protocol_sha256=sha(OUT/'review_protocol.json'),distinct_packets=len(packets),
    reason='A batched source review assigned a Google rationale to a sports-betting answer.'))
raw=score_cases('support_single',PROMPT,packets,1,3000,
    lambda r:isinstance(r,dict) and type(r.get('supported')) is bool
    and r.get('citation') in ('accurate','inaccurate','missing','not_applicable'))
# Preserve the original batch summary and write the single-review result separately.
summary=OUT/'summary.json'
batch=OUT/'summary_batch.json'
if not batch.exists():
 write(batch,read(summary))
summarize(cases,plan,replies,cr,raw)
