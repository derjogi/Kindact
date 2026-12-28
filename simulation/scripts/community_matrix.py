"""Resumable 20-year design. Each numbered batch contains three matched arms."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

import pandas as pd

from kindact_sim.comparison import ARMS, PROFILES, Settings, compare, summarize


def matrix(repeats=100):
    for profile in PROFILES:
        for population in (100, 1000, 10000):
            for draw in range(repeats):
                for shock in ('none', 'recession', 'disaster', 'funding_loss', 'outage'):
                    yield Settings(profile=profile, population=population, seed=10000+draw,
                                   months=240, shock=shock, shock_month=61, shock_duration=12)


def run(directory, first=1, last=10500):
    if not 1 <= first <= last <= 10500:
        raise ValueError('Specify inclusive batch numbers from 1 through 10500')
    directory.mkdir(parents=True, exist_ok=True)
    for i, setting in enumerate(matrix(), 1):
        if i > last:
            break
        if i < first:
            continue
        path = directory / f'batch-{i:05}.json'
        if path.exists():
            record = json.loads(path.read_text())
            if (record['settings'] != asdict(setting)
                    or sorted(x['arm'] for x in record['summary']) != sorted(ARMS)):
                raise ValueError(f'Incompatible results in {path}')
            continue
        frame = compare(setting)
        if len(frame) != 3 * setting.months or frame.groupby('month').needs_created.nunique().max() != 1:
            raise ArithmeticError(f'Incomplete or unpaired batch {i}')
        record = dict(settings=asdict(setting),
                      summary=json.loads(summarize(frame).to_json(orient='records', double_precision=12)))
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(record, allow_nan=False))
        tmp.replace(path)
        print(f'Completed {i}', flush=True)


def collect(directory):
    records = []
    for path in sorted(directory.glob('batch-*.json')):
        record = json.loads(path.read_text())
        for row in record['summary']:
            records.append(dict(row, batch=path.stem, **{k: record['settings'][k] for k in
                                                        ('profile', 'population', 'shock')}))
    if not records:
        raise ValueError('No completed batches')
    pd.DataFrame(records).to_csv(directory / 'completed.csv', index=False)
    print(f'{len(records)} of 31500 trajectories collected')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--first', type=int, default=1)
    parser.add_argument('--last', type=int, default=10500)
    parser.add_argument('--directory', type=Path, default=Path('results/community-matrix'))
    parser.add_argument('--collect', action='store_true')
    args = parser.parse_args()
    if args.collect:
        collect(args.directory)
    else:
        run(args.directory, args.first, args.last)
