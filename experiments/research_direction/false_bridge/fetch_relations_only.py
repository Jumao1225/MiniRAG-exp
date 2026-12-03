"""Bounded fallback: download only two small relational members from cached ZIP directory."""
from concurrent.futures import ThreadPoolExecutor
import json
import struct
import zlib
from fetch_openea import BASE, get_range


def fetch(item):
    dest=BASE/'data/openea'/item['name'].split('/')[-1]
    if dest.exists():return dest.name
    start=item['offset']
    data=get_range(start,start+30+len(item['name'].encode())+item['compressed']+1023)
    n,x=struct.unpack_from('<HH',data,26)
    raw=zlib.decompress(data[30+n+x:30+n+x+item['compressed']],-15)
    assert len(raw)==item['size']
    dest.write_bytes(raw)
    return dest.name


if __name__=='__main__':
    listing=json.loads((BASE/'data/openea/archive_listing.json').read_text())
    items=[x for x in listing if x['name'].endswith(('/rel_triples_1','/rel_triples_2'))]
    with ThreadPoolExecutor(max_workers=2) as executor:
        for result in executor.map(fetch,items):print(result,flush=True)
