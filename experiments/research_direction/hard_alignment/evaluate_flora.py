"""Official bilateral max assignment, sealed before local reference scoring."""
import ast
from audit_hard import *

def main():
    scores=defaultdict(dict);path=RUN/'flora_identity/alignment.ttl'
    with path.open(encoding='utf-8') as source:
        for line in source:
            fields=line.rstrip('\n').split('\t')
            if len(fields)!=5 or fields[1]!='owl:sameAs':continue
            a,b=fields[0].strip('<>'),fields[2].strip('<>');s=float(fields[4])
            scores[a][b]=s
    # Run exact upstream function body, avoiding heavyweight import side effects.
    source=BASE/'vendor/FLORA/src/alignment_base.py'
    tree=ast.parse(source.read_text(encoding='utf-8'))
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='bilateral_max_assign')
    env={};exec(compile(ast.Module(body=[fn],type_ignores=[]),str(source),'exec'),env)
    mapped=env['bilateral_max_assign'](scores);public=read(RUN/'public_pairs.json');predictions=[]
    for row in public:
        valid={k:s for k,s in mapped.get(row['left'],{}).items() if k.startswith('http://www.wikidata.org/entity/Q') and s>.1}
        predictions.append(dict(left=row['left'],right=next(iter(valid)) if len(valid)==1 else None,candidates=valid,
            abstain_reason=None if len(valid)==1 else 'nonunique_or_no_bilateral_match'))
    dest=RUN/'flora_identity/predictions.json';write(dest,predictions)
    write(RUN/'flora_identity/seal.json',dict(sha256=sha(dest),code_sha256=sha(source),test_reference_read=False,
        output_policy='exact official bilateral max assignment; score>0.1; ties abstain'))
    refs=read(RUN/'eval_only/references.json');review={r['left']:r['decision'] for r in read(RUN/'truth_ledger.json')}
    summary=[]
    for scope in ['reference_all','reference_disagreement','reference_agreement','audited_wrong','audited_correct']:
        rr=[r for r in predictions if scope=='reference_all' or scope=='reference_disagreement' and refs[r['left']]['status']=='heldout_reference_disagreement' or scope=='reference_agreement' and refs[r['left']]['status']=='reference_agreement' or scope=='audited_wrong' and review.get(r['left'])=='corroborated_wrong' or scope=='audited_correct' and review.get(r['left'])=='corroborated_correct']
        accepted=[r for r in rr if r['right']];correct=sum(r['right']==refs[r['left']]['reference'] for r in accepted)
        summary.append(dict(method='FLORA_identity_10',scope=scope,n=len(rr),accepted=len(accepted),correct=correct,wrong=len(accepted)-correct,abstain=len(rr)-len(accepted)))
    write(RUN/'flora_identity/metrics.json',summary);print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
