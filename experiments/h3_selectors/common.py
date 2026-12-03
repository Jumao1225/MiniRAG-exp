from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
BASE=Path(__file__).resolve().parent
RUN=BASE/'runs/v1'
sys.path.insert(0,str(ROOT/'experiments/h2_gold_restore'))
import experiment as e
read=e.read
write=e.write
sha=e.sha
vh=e.vh
METHODS=['Original','Global','Adaptive','MMR','Coverage']
SEED=20261017

def render(prefix,ids,texts):
    return prefix+'-----Sources-----\n```csv\n'+e.csv_text([['id','content']]+[[i,texts[c]] for i,c in enumerate(ids)])+'\n```\n'

def native_rank(candidate,anchors,env):
    import copy
    import sys
    from collections import Counter
    grouped={k:[r['entity_name'] for r in rows] for k,rows in candidate['entity_results'].items()}
    env['scorednode2chunk'](grouped,copy.deepcopy(anchors))
    function=env['kwd2chunk'];captured=[]
    def profile(frame,event,result):
        if event=='return' and frame.f_code is function.__code__:
            captured.append(Counter(frame.f_locals['final_chunk']))
    previous=sys.getprofile()
    try:
        sys.setprofile(profile)
        selected=function(grouped,[r['id'] for r in candidate['chunk_results']],30)
    finally:sys.setprofile(previous)
    ranked=[dict(chunk_id=c,score=float(s)) for c,s in captured[0].most_common()]
    assert selected==[r['chunk_id'] for r in ranked[:30]]
    return ranked
