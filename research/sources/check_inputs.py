"""Verify already obtained external research inputs, without network access or writes."""
import argparse
import csv
import hashlib
from pathlib import Path, PurePosixPath
import re

HERE = Path(__file__).resolve().parent


def catalog():
    with (HERE / 'inputs.csv').open(encoding='utf8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    seen = set()
    for r in rows:
        rel = PurePosixPath(r['path'])
        if (not rel.parts or rel.is_absolute() or '..' in rel.parts or '\\' in str(rel)
                or ':' in str(rel) or rel.parts[0] != r['group'] or len(rel.parts) < 2
                or str(rel).casefold() in seen or not re.fullmatch('[a-f0-9]{64}', r['sha256'])
                or int(r['bytes']) <= 0 or not r['source'].startswith('https://')):
            raise ValueError(f"Bad manifest row: {r['path']}")
        seen.add(str(rel).casefold())
    return rows


def valid_file(path, record):
    if not path.is_file() or path.stat().st_size != int(record['bytes']):
        return False
    digest = hashlib.sha256()
    with path.open('rb') as src:
        for block in iter(lambda: src.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest() == record['sha256']


def main():
    rows = catalog()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('group', choices=sorted({r['group'] for r in rows}))
    parser.add_argument('directory', type=Path, help='Root of this group, without the group prefix')
    parser.add_argument('--only', nargs='+', metavar='NAME', help='Check just these relative files in the group')
    opts = parser.parse_args()
    folder = opts.directory.resolve(strict=True)
    if not folder.is_dir():
        parser.error('Expected a directory')
    group = {r['path'].split('/', 1)[1]: r for r in rows if r['group'] == opts.group}
    chosen = list(dict.fromkeys(opts.only or sorted(group)))
    if not set(chosen) <= group.keys():
        parser.error('Unknown file. See inputs.csv for the allowed relative paths.')
    count = 0
    for name in chosen:
        file = (folder / name).resolve()
        if folder not in file.parents or not valid_file(file, group[name]):
            print('FAILED', name)
        else:
            count += 1
    print(f'{opts.group}: {count}/{len(chosen)} files match length and SHA-256')
    return int(count != len(chosen))


if __name__ == '__main__':
    raise SystemExit(main())
