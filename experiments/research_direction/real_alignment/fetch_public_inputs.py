"""Optional fresh setup; public data only, pinned binary/data SHA-256 checks."""
import hashlib,json,urllib.request,zipfile
from pathlib import Path

BASE=Path(__file__).resolve().parent
def get(url,dest,expected):
    if dest.exists():data=dest.read_bytes()
    else:
        req=urllib.request.Request(url,headers={'User-Agent':'MiniRAG-Research/1.0'})
        with urllib.request.urlopen(req,timeout=60) as response:data=response.read(25_000_000)
    actual=hashlib.sha256(data).hexdigest()
    if actual!=expected:raise ValueError('Public artifact hash changed; do not silently change experiment snapshot.')
    dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
    return dict(url=url,sha256=actual,bytes=len(data))

def main():
    archive=BASE/'data/openea-d-w-15k-v1.zip'
    a=get('https://huggingface.co/datasets/matchbench/openea-d-w-15k-v1/resolve/main/openea-d-w-15k-v1.zip',archive,
        'ffba56106ad2da86a38e68f64fd1192947a3176c718adb479d21ff77821fc233')
    names=['attr_triples_1','attr_triples_2','rel_triples_1','rel_triples_2','train_links','valid_links','test_links']
    with zipfile.ZipFile(archive) as z:
        for name in names:
            dest=BASE/'data/openea'/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(name))
    b=get('https://raw.githubusercontent.com/dig-team/PARIS/main/paris.jar',BASE/'data/paris/paris.jar',
        '7ba62e1298787a22694c702027566180cfa552de2c07d61bc63ea0505f96b16b')
    (BASE/'data/public_inputs_manifest.json').write_text(json.dumps(dict(dataset=a,paris=b),indent=2),encoding='utf-8')
    print('Pinned public inputs verified.')

if __name__=='__main__':main()
