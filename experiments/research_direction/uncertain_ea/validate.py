"""Frozen classical matcher, separate calibration/threshold/test; no new model."""
from pathlib import Path
import json, hashlib, platform, time
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.isotonic import IsotonicRegression
from scipy.stats import beta
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

B=Path(__file__).resolve().parent; O=B/'runs'; O.mkdir(exist_ok=True)
def dump(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
def ci(k,n):
    if not n:return [None,None]
    return [float(beta.ppf(.025,k,n-k+1)) if k else 0.,float(beta.ppf(.975,k+1,n-k)) if k<n else 1.]
def ece(p,y):
    bins=np.minimum((p*10).astype(int),9)
    return float(sum(np.sum(bins==i)/len(y)*abs(np.mean(p[bins==i])-np.mean(y[bins==i])) for i in range(10) if np.any(bins==i)))
def metrics(p,y,match,present,t,groups=None):
    a=p>=t; n=len(y); acc=int(a.sum()); good=int((a&y).sum()); bad=acc-good; m=int(match.sum())
    result=dict(n=n,accepted=acc,correct=good,wrong=bad,risk=bad/acc if acc else None,risk_CI95=ci(bad,acc),precision=good/acc if acc else None,correct_coverage=good/m if m else None,correct_coverage_CI95=ci(good,m),acceptance=acc/n,rejection=1-acc/n,candidate_recall=float(present[match].mean()),candidate_missing_errors=int((a&match&~present).sum()),no_match_errors=int((a&~match).sum()),ranking_errors=int((a&match&present&~y).sum()),ECE=ece(p,y),Brier=float(np.mean((p-y)**2)),NLL=float(-np.mean(y*np.log(np.clip(p,1e-8,1-1e-8))+(1-y)*np.log(np.clip(1-p,1e-8,1-1e-8)))))
    if groups is not None:
        _,g=np.unique(groups,return_inverse=True); ng=g.max()+1
        counts=np.array([np.bincount(g,weights=v,minlength=ng) for v in [a,a&y,a&~y,match]])
        draws=np.random.default_rng(901).integers(0,ng,size=(500,ng)); sums=counts[:,draws].sum(axis=2)
        for key,num,den in [('risk_bootstrap_CI95',2,0),('correct_coverage_bootstrap_CI95',1,3)]:
            values=sums[num,sums[den]>0]/sums[den,sums[den]>0]
            result[key]=np.quantile(values,[.025,.975]).tolist() if len(values) else [None,None]
    return result
def threshold(p,y,r):
    # Maximal acceptance at empirical validation risk, complete tie groups only.
    vals=np.unique(p); valid=[t for t in vals if np.mean(~y[p>=t])<=r]
    return float(min(valid)) if valid else 1.000001
def main():
    start=time.time(); D=B/'data/dblp_acm'
    l=pd.read_csv(D/'DBLP2.csv',encoding='latin1').fillna(''); rr=pd.read_csv(D/'ACM.csv',encoding='latin1').fillna(''); mp=pd.read_csv(D/'DBLP-ACM_perfectMapping.csv',encoding='latin1')
    assert not mp.duplicated().any() and mp.idDBLP.is_unique and mp.idACM.is_unique
    assert l.id.is_unique and rr.id.is_unique
    gold=dict(zip(mp.idDBLP,mp.idACM)); ri={v:i for i,v in enumerate(rr.id)}
    assert set(gold)<=set(l.id) and set(gold.values())<=set(rr.id)
    target=np.array([ri[gold[v]] if v in gold else -1 for v in l.id]); match=target>=0
    fields=['title','authors','venue','year']
    def texts(df):return df[fields].astype(str).agg(' ; '.join,axis=1).str.lower().tolist()
    manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in D.glob('*.csv')}
    audit=dict(left=len(l),right=len(rr),links=len(mp),unmatched_left=int((~match).sum()),unmatched_right=len(rr)-len(mp),one_to_one=True,official_left_count=2614,actual_left_count=len(l),exact_duplicate_left_attributes=int(l.duplicated(fields).sum()),empty_title_left=int((l.title=='').sum()),sha256=manifest,no_match_scope='conditional on published complete mapping; not externally adjudicated')
    dump(O/'audit.json',audit)
    results=[]; curves=[]; examples=[]; splits=[]
    for seed in [61019,61020,61021]:
      rng=np.random.default_rng(seed)
      for protocol in ['random','time']:
        eligible=np.arange(len(l)) if protocol=='random' else np.flatnonzero(l.year.astype(int)<2003)
        # Conservative duplicate-attribute groups: never place identical evidence across splits.
        keys=l[fields].astype(str).agg('\x1f'.join,axis=1).to_numpy()
        groups=rng.permutation(np.unique(keys[eligible])); a,b,c=(np.array([.4,.6,.8])*len(groups)).astype(int)
        train,cal,val,test=[eligible[np.isin(keys[eligible],g)] for g in np.split(groups,[a,b,c])]
        if protocol=='time':
            train,cal,val=[eligible[np.isin(keys[eligible],g)] for g in np.split(groups,[int(.5*len(groups)),int(.75*len(groups))])]; test=np.flatnonzero(l.year.astype(int)>=2003)
        assert not(set(cal)&set(val) or set(cal)&set(test) or set(train)&set(test) or set(val)&set(test))
        splits.append(dict(seed=seed,protocol=protocol,train=l.id.iloc[train].tolist(),cal=l.id.iloc[cal].tolist(),val=l.id.iloc[val].tolist(),test=l.id.iloc[test].tolist()))
        vec=TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),min_df=2,max_features=100000,sublinear_tf=True,dtype=np.float32)
        vec.fit(texts(l.iloc[train])+texts(rr)); scores=(vec.transform(texts(l))@vec.transform(texts(rr)).T).toarray()
        order=np.argsort(-scores,axis=1,kind='stable')[:,:51]
        def obs(ids,remove=0):
            cand=order[ids,:50].copy(); removed=np.zeros(len(ids),bool)
            if remove:
                # Same paired deletion mask across methods; gold used only for intervention.
                u=np.random.default_rng(seed+97).random(len(ids))<remove
                for j,i in enumerate(ids):
                    if u[j] and match[i] and target[i] in cand[j]:
                        cand[j]=np.r_[cand[j][cand[j]!=target[i]],order[i,50]]; removed[j]=True
            s=scores[ids[:,None],cand]; y=cand[:,0]==target[ids]; present=(cand==target[ids,None]).any(axis=1)&match[ids]
            return s[:,0],s[:,0]-s[:,1],y,present,cand,removed
        cs,cm,cy,*_=obs(cal); vs,vm,vy,*_=obs(val)
        pl=LogisticRegression(C=1e6,solver='lbfgs',max_iter=2000).fit(cs[:,None],cy)
        iso=IsotonicRegression(out_of_bounds='clip').fit(cs,cy)
        methods={'score':lambda s,m:s,'margin':lambda s,m:m,'platt':lambda s,m:pl.predict_proba(s[:,None])[:,1],'isotonic':lambda s,m:iso.predict(s)}
        for condition,drop in ([('A',0),('B10',.1),('B30',.3)] if protocol=='random' else [('C_year2003',0)]):
          s,m,y,present,cand,removed=obs(test,drop)
          for name,fn in methods.items():
            vp=fn(vs,vm); p=np.clip(fn(s,m),0,1)
            for risk in [.01,.05]:
                t=threshold(vp,vy,risk); out=metrics(p,y,match[test],present,t,keys[test])
                results.append(dict(seed=seed,protocol=protocol,condition=condition,method=name,target_risk=risk,threshold=t,validation_accepted=int((vp>=t).sum()),validation_wrong=int(((vp>=t)&~vy).sum()),**out))
                if seed==61019 and risk==.05:
                    for j in np.flatnonzero((p>=t)&~y)[:5]:
                        i=test[j]; examples.append(dict(condition=condition,method=name,left=str(l.id.iloc[i]),title=l.title.iloc[i],predicted=str(rr.id.iloc[cand[j,0]]),predicted_title=rr.title.iloc[cand[j,0]],gold=str(gold.get(l.id.iloc[i],'')),score=float(p[j]),cause='no_match' if not match[i] else ('candidate_missing' if not present[j] else 'ranking')))
            pts=[dict(coverage=float(np.mean(p>=t)),risk=float(np.mean(~y[p>=t]))) for t in np.unique(p)[::-1]]
            aurc=sum((q['coverage']-(pts[j-1]['coverage'] if j else 0))*q['risk'] for j,q in enumerate(pts))
            curves.append(dict(seed=seed,condition=condition,method=name,AURC=aurc,points=pts))
          for name,t in [('accept_all',-1),('reject_all',2)]:
            results.append(dict(seed=seed,protocol=protocol,condition=condition,method=name,target_risk=None,threshold=t,**metrics(s,y,match[test],present,t)))
          # Sealed candidate outputs contain no labels; labels saved separately for reproducibility.
          np.savez_compressed(O/f'predictions_{seed}_{condition}.npz',ids=test,candidates=cand,scores=scores[test[:,None],cand],removed=removed)
    dump(O/'splits.json',splits); dump(O/'results.json',results); dump(O/'curves.json',curves); dump(O/'failure_cases.json',examples)
    pd.DataFrame(results).to_csv(O/'results.csv',index=False)
    fig,axes=plt.subplots(1,4,figsize=(17,4),sharey=True)
    for ax,cond in zip(axes,['A','B10','B30','C_year2003']):
        for curve in curves:
            if curve['seed']==61019 and curve['condition']==cond:
                pts=curve['points']; ax.plot([q['coverage'] for q in pts],[q['risk'] for q in pts],label=curve['method'])
        ax.axhline(.05,color='gray',ls=':'); ax.set(title=cond,xlabel='Accepted / all source entities',ylim=(0,.6)); ax.grid(alpha=.2)
    axes[0].set_ylabel('Wrong / accepted'); axes[-1].legend(); fig.tight_layout(); fig.savefig(O/'risk_coverage.png',dpi=160); plt.close(fig)
    dump(O/'run_manifest.json',dict(seconds=time.time()-start,python=platform.python_version(),seeds=[61019,61020,61021],model='existing char TF-IDF cosine recipe; refit on new dataset, no new architecture',K=50,identity_features_excluded=['id'],threshold_rule='max acceptance with empirical validation risk <= target; no finite-sample guarantee',CI='pointwise Clopper-Pearson 95%, conditional iid entities; no simultaneous guarantee',source_url='https://dbs.uni-leipzig.de/files/datasets/DBLP-ACM.zip'))
    print(json.dumps(audit,ensure_ascii=False)); print('completed',len(results),'rows',flush=True)
if __name__=='__main__':main()
