"""Windows extended-path JSON I/O; artifact paths, bytes and hashes stay unchanged."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def native(path):
    value = os.path.abspath(os.fspath(path))
    if os.name == 'nt' and not value.startswith('\\\\?\\'):
        value = '\\\\?\\UNC\\' + value[2:] if value.startswith('\\\\') else '\\\\?\\' + value
    return Path(value)


def read(path):
    return json.loads(native(path).read_text(encoding='utf-8-sig'))


def write(path, value):
    plain = Path(os.path.abspath(os.fspath(path)))
    if not plain.is_relative_to(ROOT):
        raise ValueError('Recovery writes must stay within the MiniRAG workspace')
    target = native(plain)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + '.pending')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temp, target)


def freeze(path, value):
    if native(path).exists():
        if read(path) != value:
            raise RuntimeError(f'Frozen artifact differs: {path}')
    else:
        write(path, value)


def sha(path):
    result = hashlib.sha256()
    with native(path).open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def install(app):
    app.runner.read = read
    app.runner.write = write
    app.runner.frozen = freeze
    app.runner.sha = sha
    app.ev.read = read
    app.ev.write = write
    app.ev.freeze = freeze
