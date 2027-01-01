"""Build an offline explorer from the two complete community studies."""
import argparse
import json
from pathlib import Path

import pandas as pd

from kindact_sim.comparison import Settings, compare
from scripts.study_access import policies

GROUPS = {
    'wide': ('reference', 'no buyers', 'fee', '75% operations', 'smaller', 'reference no gate',
             'reference promised', 'candidate', 'no gate', 'no gate 1 USD', 'no daily cap', 'no decay'),
    'stretch': ('candidate', 'no gate', 'no gate 1 USD', 'no gate half cost', 'no daily cap',
                'no gate half price', 'no gate no buyers', 'reference'),
    'fixed': ('candidate', 'no gate', 'no daily cap', '2x budget', 'no buyers candidate',
              'no gate 1 USD', 'no decay'),
}
ACCESS = {'candidate': 'candidate', 'no gate': 'no gate', 'no gate half price': 'no gate half price',
          'no gate no buyers': 'no gate no buyers', 'transfer': 'old sales model',
          'transfer0': 'transfer no buyers'}
FIELDS = {
    'seed': 'seed', 'profile': 'profile', 'sustainable': 'sustainable', 'solvent': 'solvent',
    'sustainable_daily': 'daily', 'operating_gap': 'gap', 'reserve_change': 'change',
    'service_ratio': 'paid_share', 'availability_ratio': 'open_share', 'daily_availability_ratio': 'day_share',
    'vs_coordination_benefit': 'vs_coord', 'vs_coordination_resolved': 'vs_coord_resolved',
    'reserve_transfer_usd': 'transfer', 'fees_usd': 'fees', 'sales_usd': 'sales',
    'cash_paid': 'cash_paid', 'operating_cost': 'cost', 'active': 'active', 'queue': 'queue',
}
BUYERS = {'renewal_attempts': 'due', 'renewals': 'repeat', 'first_sales': 'first', 'provider_usd': 'provider'}


def select(frame, name, seeds):
    rows = frame[frame.policy == name].sort_values('seed')
    if rows.seed.tolist() != list(seeds):
        raise ValueError(f'Incomplete or duplicated rows for {name}. Run the full study first.')
    return rows


def records(rows, buyers=False):
    columns = FIELDS | BUYERS if buyers else FIELDS
    checks = ['coverage', 'unfunded_cost', 'reserve_breach', 'months']
    if rows[[*columns, *checks]].isna().any().any():
        raise ValueError('Missing financial data')
    data = rows[list(columns)].rename(columns=columns)
    data['short'] = rows.coverage < 1.
    data['lower'] = rows.reserve_change < -1e-8
    data['unpaid'] = rows.unfunded_cost >= 1e-8
    data['breach'] = rows.reserve_breach > 0
    data['closed'] = (rows.months * (1 - rows.availability_ratio)).round().astype(int)
    failed = (data.short | data.lower | data.unpaid | data.breach |
              (data.open_share < .95) | (data.paid_share < .95))
    daily = data.sustainable & (data.day_share >= .95)
    if (failed == data.sustainable).any() or (daily != data.daily).any():
        raise ValueError('Inconsistent financial screen')
    return data.to_dict(orient='records')


def queue_example():
    settings = Settings(seed=5001, months=240, formal_scale=1.2, informal_scale=1.1)
    cases = dict(policies(settings))
    paths = []
    for name in ('candidate', 'no gate'):
        s = cases[name]
        k = compare(s).query("arm == 'kindact'").copy()
        k['opening_cc'] = k.supply.shift(fill_value=s.initial_supply) - k.demurrage_cc
        k['opening_usd'] = k.reserve.shift(fill_value=s.initial_reserve)
        paths.append(k[['opening_cc', 'opening_usd', 'cash_paid', 'queue', 'queue_decay',
                        'active', 'withdrawals', 'open_days']].to_dict(orient='records'))
    return paths


def build(directory):
    raw = pd.read_csv(directory / 'access' / 'cases.csv')
    access = raw[raw.months == 240]
    seeds = range(10000, 10105)
    output = {'fresh': {label: records(select(access, key, seeds)) for label, key in ACCESS.items()}}
    # Both experiments use ordinary sales with transfers as a comparison.
    controls = set(ACCESS.values()) - {'old sales model'}
    buyer_keys = [name for name, _ in policies(Settings()) if name not in controls]
    output['buyers'] = {key: records(select(access, key, seeds), buyers=True) for key in buyer_keys}
    for group, names in GROUPS.items():
        filename = 'long' if group == 'fixed' else group
        frame = pd.read_csv(directory / 'launch' / f'{filename}.csv')
        seeds = range(5000, 5010) if group == 'fixed' else range(42, 77)
        output[group] = {key: records(select(frame, key, seeds)) for key in names}
    launch = pd.read_csv(directory / 'launch' / 'launch.csv')
    regular = select(launch, 'PRD cash proxy', range(42, 77))
    equal = select(launch, 'equal coordination cost', range(42, 77))
    output['launch'] = [regular.coordination_contract.tolist(), regular.kindact_contract.tolist()]
    output['same'] = equal.coordination_contract.tolist()
    output['paths'] = queue_example()
    output['days'] = [month['open_days'] for month in output['paths'][0]]
    template = Path(__file__).with_name('explorer.html').read_text(encoding='utf-8')
    payload = json.dumps(output, separators=(',', ':'), allow_nan=False).replace('<', '\\u003c')
    return template.replace('__KINDACT_DATA__', payload)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=Path('results'))
    args = parser.parse_args()
    path = args.directory / 'Kindact-explorer.html'
    path.write_text(build(args.directory), encoding='utf-8')
    print(path)
