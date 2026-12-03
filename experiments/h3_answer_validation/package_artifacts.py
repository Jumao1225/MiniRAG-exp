"""Hash the final local experiment package, excluding the manifest itself."""
import run_generation as g

def main():
    assert g.read(g.RUN/'final_validation.json')['status']=='PASS'
    target=g.RUN/'artifact_manifest.json'
    report=g.ROOT/'experiments/h3_selectors/H3_FINAL_RESEARCH_ANALYSIS.md'
    assert report.exists()
    files=[p for p in g.BASE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p!=target and p.suffix!='.pending']+[report]
    g.write(target,dict(files={str(p.relative_to(g.ROOT)):g.sha(p) for p in sorted(files)},
        note='Local experiment artifacts include verbatim dialogue Contexts. Hashes do not make data anonymous. No credentials included.'))
    print('Packaged',len(files),'artifact hashes')

if __name__=='__main__': main()
