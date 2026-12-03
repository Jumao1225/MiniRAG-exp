"""Source restriction with equal target-document coverage; no labels or models."""
from __future__ import annotations
from local_stage1 import render,digest
from typed_join_selector import AddressGraph,source_address

METHODS=('Current','DocScope','StrictScope')
POLICY=dict(version='source-scope-v1',eligibility='unique_source_address_and_complete_target_already_retrieved',
    graph_policy='keep_original_prefix_in_DocScope_remove_unaligned_aggregate_in_StrictScope',
    retrieval_expansion=False,reader_prompt_change=False,max_chunks=30)


def restrict(question,current,graph,count,budget):
    address=source_address(question);lookup=graph.lookup(address,'index')
    assert lookup==graph.lookup(address,'scan')
    prefix=current['context'].split('-----Sources-----')[0]
    result={m:dict(current) for m in METHODS}
    trace=dict(source_address=address,lookup=lookup,eligible=False,reason=lookup['status'])
    if lookup['status']!='unique_source_address':return result,trace
    ids=lookup['chunk_ids']
    if not set(ids)<=set(current['selected_chunk_ids']):
        trace['reason']='target_document_not_complete_in_current_no_expansion';return result,trace
    if len(ids)>30:
        trace['reason']='target_exceeds_chunk_limit';return result,trace
    proposed={}
    for method,selected_prefix in [('DocScope',prefix),('StrictScope','')]:
        context=render(selected_prefix,ids,graph.chunks);tokens=count(context)
        if tokens>budget:
            trace['reason']='complete_source_exceeds_original_budget';return result,trace
        proposed[method]=dict(selected_chunk_ids=list(ids),context=context,context_sha256=digest(context),
            prompt_tokens=tokens,constraint_used=True,fallback_reason=None)
    if all(v['context']==current['context'] for v in proposed.values()):
        trace['reason']='already_scoped';return result,trace
    result.update(proposed)
    trace.update(eligible=True,reason='unique_complete_source_restriction',allowed_doc_ids=lookup['doc_ids'],
        target_chunk_ids=ids,removed_chunk_ids=[c for c in current['selected_chunk_ids'] if c not in ids],
        target_coverage_identical=True,graph_removed_only_in_StrictScope=True)
    return result,trace
