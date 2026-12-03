"""Fetch selected OpenEA v2.0 D_W_15K_V1 members using ZIP HTTP ranges."""
import hashlib
import io
import json
from pathlib import Path
import struct
import urllib.request
import urllib.error
import zipfile
import zlib

BASE = Path(__file__).resolve().parent
URL = 'https://ndownloader.figshare.com/files/34234391'
SIZE = 248800649


def get_range(start, end):
    for attempt in range(3):
        req = urllib.request.Request(URL, headers={'Range': f'bytes={start}-{end}', 'User-Agent': 'KG-research-diagnostic/1.0'})
        try:
            with urllib.request.urlopen(req, timeout=45) as response:
                if response.status != 206:
                    raise RuntimeError(f'Range unavailable: {response.status}')
                data = response.read()
                if len(data) != end-start+1:
                    raise RuntimeError('Unexpected range size')
                return data
        except urllib.error.HTTPError as error:
            if error.code != 500 or attempt == 2:
                raise
            print(f'Transient server 500, range {start}-{end}, retry {attempt+1}',flush=True)


def main():
    out = BASE/'data/openea'
    out.mkdir(parents=True, exist_ok=True)
    tail = get_range(SIZE-65536, SIZE-1)
    eocd = tail.rfind(b'PK\x05\x06')
    vals = struct.unpack_from('<4s4H2IH', tail, eocd)
    cd_size, cd_offset = vals[5:7]
    cd = get_range(cd_offset, cd_offset+cd_size-1)
    # ZIP reader needs central directory and EOCD, with corrected directory offset.
    ending = bytearray(tail[eocd:])
    struct.pack_into('<I', ending, 16, 0)
    listing = zipfile.ZipFile(io.BytesIO(cd+ending))
    (out/'archive_listing.json').write_text(json.dumps([
        dict(name=x.filename,size=x.file_size,compressed=x.compress_size,offset=x.header_offset)
        for x in listing.infolist() if 'D_W_15K_V1/' in x.filename],indent=2),encoding='utf-8')
    wanted = [x for x in listing.infolist() if '/D_W_15K_V1/' in '/'+x.filename
              and (x.filename.split('/')[-1] in ('ent_links','rel_triples_1','rel_triples_2','attr_triples_1','attr_triples_2')
                   or '/721_5fold/1/' in x.filename)]
    if not wanted:
        raise RuntimeError('Subset not found: '+str(listing.namelist()[:15]))
    records = []
    remaining = [x for x in wanted if not x.is_dir() and not (out/x.filename.split('D_W_15K_V1/',1)[1]).exists()]
    block_start = min((x.header_offset for x in remaining), default=0)
    block_end = max((x.header_offset+30+len(x.filename.encode())+x.compress_size+1024 for x in remaining), default=-1)
    block = get_range(block_start, block_end) if remaining else b''
    for item in wanted:
        if item.is_dir():
            continue
        dest = out / item.filename.split('D_W_15K_V1/',1)[1]
        if not dest.exists():
            offset = item.header_offset-block_start
            head = block[offset:offset+30]
            nlen, xlen = struct.unpack_from('<HH', head, 26)
            start = item.header_offset+30+nlen+xlen
            raw = block[start-block_start:start-block_start+item.compress_size]
            data = zlib.decompress(raw, -15) if item.compress_type == 8 else raw
            assert len(data)==item.file_size and zlib.crc32(data)&0xffffffff==item.CRC
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        records.append(dict(member=item.filename, bytes=dest.stat().st_size,
                            compressed_bytes=item.compress_size, crc32=item.CRC,
                            sha256=hashlib.sha256(dest.read_bytes()).hexdigest()))
        print(item.filename, dest.stat().st_size, flush=True)
    (out/'download_manifest.json').write_text(json.dumps(dict(
        source='OpenEA dataset v2.0 / D_W_15K_V1', article='https://api.figshare.com/v2/articles/19258760',
        url=URL, archive_size=SIZE, range_download=True, files=records),indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
