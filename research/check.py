"""Run the offline supplement checks. Standard library, Python 3.11+."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import math
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def require(ok, what):
    if not ok:
        raise ValueError(f'Check failed: {what}')


def rows(name):
    with (HERE / name).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter='\t' if name.endswith('.tsv') else ','))


def verify_hashes():
    seen = set()
    for line in (HERE / 'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        h, ref = line.split('  ', 1)
        f = (HERE / ref).resolve(strict=True)
        require(HERE in f.parents and f not in seen, ref)
        require(sha256(f.read_bytes()).hexdigest() == h, ref)
        seen.add(f)
    require(seen, 'manifest')
    print(f'Checked {len(seen)} files.', flush=True)


def sim():
    frames = rows('simulation/exposures.csv')
    summary = rows('../af-lab/examples/sim/summary.csv')
    keys = set()
    counts = defaultdict(Counter)
    for f in frames:
        key = tuple(f[k] for k in ('scene', 'policy', 'seed', 'phase_ms', 'frame'))
        keys.add(key)
        counts[key[:2]][f['status']] += 1
    require(len(keys) == len(frames) == 18816 and len(counts) == len(summary) == 42,
            'exposure keys')
    for r in summary:
        c = counts[r['scene'], r['policy']]
        for state, field in (('hit', 'hits'), ('hidden', 'hidden'),
                             ('near', 'near_misses'), ('far', 'far_misses')):
            require(c[state] == int(r[field]), [r['scene'], r['policy'], state])
        require(c.total() - c['hidden'] == int(r['visible']), 'exposure denominator')
        require(abs(100 * c['hit'] / int(r['visible']) - float(r['hit_pct'])) < 1e-7, 'hit pct')
    trials = rows('simulation/holdout_trials.csv')
    groups = defaultdict(list)
    for r in trials:
        groups[r['case_id']].append(r)
    holdouts = rows('../af-lab/examples/sim/holdout.csv')
    require(len(groups) == len(holdouts) == 66 and len(trials) == 2640, 'holdout keys')
    for h in holdouts:
        case = groups[h['case_id']]
        require(len(case) == 40, 'holdout group')
        for window in ('all_', 'post_', 'first_'):
            n = sum(int(r[window + 'n']) for r in case)
            require(n == int(h[window + 'n']), window)
            for metric in ('test', 'base'):
                hits = sum(int(r[window + metric]) for r in case)
                pct = h[window + metric + '_pct']
                if n:
                    require(abs(100 * hits / n - float(pct)) < 1e-7, window + metric)
                else:
                    require(not pct and not hits, 'zero denominator')
    print('Matched 18,816 exposures and 2,640 paired trials to both simulation summaries.', flush=True)


def geometry():
    frames = {r['id']: r for r in rows('z5ii/frames.csv')}
    labels = {r['FileName'].split('.')[0]: r['AFPointsUsed'].split(',')
              for r in rows('z5ii/af-fields.tsv')}
    points = rows('z5ii/points.csv')
    require(len(frames) == len(labels) == 11 and len(points) == 287, 'Z5II counts')
    active = defaultdict(list)
    for r in points:
        active[r['id']].append(r['point'])
        require(r['crop'] == frames[r['id']]['crop'], 'crop')
        for model in ('fp_full', 'fp_output', 'nfview', 'digikam'):
            x, y = (float(r[model + axis]) for axis in ('_x', '_y'))
            inside = 0 <= x < int(r['width']) and 0 <= y < int(r['height'])
            require(inside == bool(int(r[model + '_inside'])), 'image bounds')
            if model != 'fp_full':
                d = math.hypot(x - float(r['fp_full_x']), y - float(r['fp_full_y']))
                require(abs(d - float(r[model + '_vs_fp_full_px'])) < 0.0002, model)
    for i, f in frames.items():
        require(Counter(active[i]) == Counter(labels[i]), i)
        require(len(active[i]) == int(f['point_count']), 'point count')
    print('Matched all 287 observations to 11 AF point lists.', flush=True)


if __name__ == '__main__':
    if not __debug__:
        sys.exit('Run without -O to keep checks enabled.')
    verify_hashes()
    sim()
    geometry()
    for args in (['data-build/build.py'], ['verification/check_published.py'],
                 ['-m', 'unittest', 'discover', '-s', 'notes/z50ii', '-p', 'test_verify.py']):
        subprocess.run([sys.executable, '-B', *args], cwd=HERE, check=True)
    print('All offline supplement checks passed.')
