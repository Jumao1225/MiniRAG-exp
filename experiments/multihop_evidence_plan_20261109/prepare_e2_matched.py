"""Build and audit whole-chunk E2 replacement contexts before generation."""
import itertools
import json
from pathlib import Path
import tiktoken
from evaluate import fact_covered, intervals_for, read, sha, write

BASE = Path(__file__).resolve().parent
RUN = BASE / 'runs/v1'
OUT = RUN / 'e2_matched_v2'
SAMPLE = RUN / 'e2/sample.json'
ENC = tiktoken.get_encoding('o200k_base')

def render(ids, chunks):
    return '\n\n'.join(f'[Source {cid}]\n' + chunks[cid]['text'] for cid in ids)

def tokens(text):
    return len(ENC.encode(text, disallowed_special=()))

def main():
    sample = read(SAMPLE)
    for name, digest in sample['inputs'].items():
        assert sha(RUN / name) == digest
    chunks = {c['id']: c for c in read(RUN / 'chunks.json')}
    corpus = {d['url']: d['body'] for d in read(BASE.parents[1] / 'dataset/MultiHop-RAG/raw/corpus.json')}
    bodies = {d['id']: corpus[d['url']] for d in read(BASE.parents[1] / 'dataset/MultiHop-RAG/document_manifest.json')}
    evaluations = {r['qid']: r for r in read(RUN / 'data/dev_evaluation.json')}
    outcomes = []
    for qid in sample['sample']:
        trace = read(RUN / 'traces' / f'{qid}.json')
        evidence = evaluations[qid]['evidence']
        gold_docs = {e['doc_id'] for e in evidence}
        original = trace['stages']['selected']
        pool = trace['stages']['reranked100']
        hits = lambda ids: [fact_covered(e, intervals_for(ids, chunks), bodies) for e in evidence]
        baseline_hits = hits(original)
        selected = list(original)
        additions = []
        while not all(hits(selected)):
            before = sum(hits(selected))
            candidates = [cid for cid in pool if cid not in selected]
            best = min(candidates, key=lambda cid: (-(sum(hits(selected + [cid]))-before), tokens(render([cid], chunks)), cid))
            if sum(hits(selected + [best])) == before:
                break
            additions.append(best)
            selected.append(best)
        removable = [i for i,cid in enumerate(original) if chunks[cid]['doc_id'] not in gold_docs]
        result = None
        # Freeze whole-block replacement with exact slot count and <=5% B/C length difference.
        for positions in itertools.combinations(reversed(removable), len(additions)):
            if not additions or not all(hits(selected)):
                break
            b = list(original)
            c = list(original)
            used = set(original) | set(additions)
            pairs = []
            retained_docs = {chunks[cid]['doc_id'] for i,cid in enumerate(original) if i not in positions}
            restored_docs = set(retained_docs)
            control_docs = set(retained_docs)
            possible = True
            for position, added in zip(positions, additions):
                b[position] = added
                target = tokens(render([added], chunks))
                adds_source = chunks[added]['doc_id'] not in restored_docs
                controls = [cid for cid in pool if cid not in used and chunks[cid]['doc_id'] not in gold_docs and (chunks[cid]['doc_id'] not in control_docs) == adds_source]
                if not controls:
                    possible = False
                    break
                control = min(controls, key=lambda cid: (abs(tokens(render([cid], chunks))-target),cid))
                c[position] = control
                used.add(control)
                restored_docs.add(chunks[added]['doc_id'])
                control_docs.add(chunks[control]['doc_id'])
                pairs.append(dict(position=position, removed=original[position], gold_added=added, control_added=control))
            if not possible:
                continue
            contexts = {arm:render(ids,chunks) for arm,ids in [('A',original),('B',b),('C',c)]}
            lengths = {arm:tokens(text) for arm,text in contexts.items()}
            source_counts = {arm:len({chunks[cid]['doc_id'] for cid in ids}) for arm,ids in [('A',original),('B',b),('C',c)]}
            assert source_counts['B'] == source_counts['C']
            if max(lengths.values()) > 6000 or abs(lengths['B']-lengths['C'])/lengths['B'] > .05:
                continue
            if not all(hits(b)) or hits(c) != baseline_hits:
                continue
            assert contexts['A'] == trace['context']
            result = dict(qid=qid,question=trace['question'],status='CONTEXTS_VALIDATED_SEMANTIC_REVIEW_PENDING',
                contexts=contexts,chunk_ids=dict(A=original,B=b,C=c),tokens=lengths,source_counts=source_counts,
                replacements=pairs,fact_hits=dict(A=baseline_hits,B=hits(b),C=hits(c)),
                caveat='Non-Gold source exclusion does not rule out alternative semantic support. Whole chunks may have incomplete boundary sentences. Source counts and token positions can differ.')
            break
        if result is None:
            result = dict(qid=qid,status='UNMATCHED',reason=('No positive-gain whole-block completion' if not all(hits(selected)) else 'Insufficient removable non-Gold slots' if len(removable)<len(additions) else 'No feasible source-count-matched controls within 6000 tokens under fixed greedy search'),
                          missing_facts=len(evidence)-sum(baseline_hits),added_blocks=len(additions))
        path = OUT / 'contexts' / f'{qid}.json'
        if path.exists():
            assert read(path) == result
        else:
            write(path,result)
        outcomes.append({k:v for k,v in result.items() if k in ('qid','status','reason','tokens','source_counts')})
    summary = dict(sample_size=len(outcomes),validated=sum(r['status'].startswith('CONTEXTS_VALIDATED') for r in outcomes),
        generation_requests=0,rows=outcomes,code_sha256=sha(Path(__file__)),sample_sha256=sha(SAMPLE),
        matching='whole chunk, same replacement slots, <=6000 o200k tokens, B/C length difference <=5%; equal B/C unique source count',
        next='Review replacement context and matched-control residuals, then freeze eligible generation cohort.')
    write(OUT/'context_preflight.json',summary)
    print(json.dumps({k:v for k,v in summary.items() if k!='rows'},ensure_ascii=False))

if __name__ == '__main__':
    main()
