"""Replay withdrawal rules and annual Hypercert purchases on matched populations."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import pandas as pd

from kindact_sim.comparison import Settings, _run, summarize
from kindact_sim.study import design


def smaller_launch(point):
    return replace(point, initial_supply=50_000., initial_reserve=10_000.,
                   gate=20_000., access_fee=2., reserve_share=.75)


def policies(point):
    candidate = smaller_launch(point)
    yield 'candidate', candidate
    unlocked = replace(candidate, gate=0.)
    yield 'no gate', unlocked
    yield 'no gate half price', replace(unlocked, price=point.price / 2)
    yield 'no gate no buyers', replace(unlocked, external_budget=0.)
    base = replace(unlocked, replenish_reserve=True)
    yield 'transfer no buyers', replace(base, external_budget=0.)
    yield 'old sales model', base
    yield 'old no member fee', replace(base, access_fee=0.)
    yield 'old provider gets 25 percent', replace(base, provider_share=.25)
    # Upper bound at this price. Budget covers every resident in every month.
    yield 'sell all next month', replace(base, sale_probability=1.,
                                         external_budget=base.price * base.population * base.months)
    annual = replace(base, renewal_rate=.75, renewal_budget='additional')
    for rate in (.5, .75, .9):
        yield f'{rate*100:.0f} additional budget', replace(annual, renewal_rate=rate)
    for name, cfg in [('75', annual), ('75 loyal', replace(annual, renewal_mode='loyal'))]:
        yield name + ' shared budget', replace(cfg, renewal_budget='shared')
        yield name + ' provider gets 25 percent', replace(cfg, provider_share=.25)
        yield name + ' rights from year six', replace(cfg, rights_start_month=61)
        yield name + ' no sales until year six', replace(cfg, sales_start_month=61, rights_start_month=61)
    yield '75 loyal group', replace(annual, renewal_mode='loyal')
    yield '75 no member fee', replace(annual, access_fee=0.)
    yield '75 loyal no membership', replace(annual, renewal_mode='loyal', access_fee=0.)


def run_point(point):
    if point.months != 240:
        raise ValueError('The access study needs the full 240-month trajectory')
    # The policy changes above affect only the currency arm. Run the same
    # neighbours once and reuse both controls for every policy in this draw.
    controls = pd.DataFrame.from_records(
        row for arm in ('conventional', 'coordination')
        for row in _run(replace(point, arm=arm), 1))
    settings = list(policies(point))
    paths = []
    for draw, (_, config) in enumerate(settings, 1):
        paths.append(controls.assign(draw=draw))
        paths.append(pd.DataFrame.from_records(_run(config, draw)))
    frame = pd.concat(paths, ignore_index=True)
    results = []
    for months in (36, 60, 120, 240):
        summary = summarize(frame[frame.month <= months])
        rows = summary.loc[summary.arm == 'kindact'].copy()
        rows['months'] = months
        rows['profile'] = point.profile
        rows['policy'] = [settings[i-1][0] for i in rows.draw]
        results.append(rows[['months', 'policy', 'seed', 'profile', 'sustainable', 'sustainable_daily',
                             'solvent', 'operating_gap', 'coverage', 'reserve_change', 'operating_cost',
                             'fees_usd', 'reserve_transfer_usd', 'gross_sales_usd', 'sales_usd',
                             'provider_usd', 'cash_paid', 'availability_ratio', 'daily_availability_ratio',
                             'service_ratio', 'issued', 'sold', 'renewal_attempts', 'renewals',
                             'first_sales', 'inventory', 'benefit', 'vs_coordination_benefit',
                             'vs_coordination_resolved', 'active', 'queue', 'reserve_breach', 'unfunded_cost']])
    return pd.concat(results, ignore_index=True)


def aggregate(cases):
    rows = cases.assign(
        both=cases.sustainable & (cases.vs_coordination_benefit > 0),
        monthly_sales=cases.sales_usd / cases.months,
        missed=cases.renewal_attempts - cases.renewals)
    return rows.groupby(['months', 'policy'], as_index=False).agg(
        cases=('seed', 'size'), passed=('sustainable', 'sum'), both=('both', 'sum'),
        passed_daily=('sustainable_daily', 'sum'), median_monthly_sales=('monthly_sales', 'median'),
        attempts=('renewal_attempts', 'sum'), renewed=('renewals', 'sum'), missed=('missed', 'sum'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=Path('results/access'))
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--limit', type=int, choices=range(1, 106), metavar='1..105', default=105,
                        help='Run the first N points of the fixed 105-point design.')
    args = parser.parse_args()
    points = list(design(Settings(seed=10000, months=240, shock_month=19), 105))
    args.directory.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(args.workers) as pool:
        results = []
        for i, rows in enumerate(pool.map(run_point, points[:args.limit]), 1):
            results.append(rows)
            print(f'Completed {i}/{args.limit}', flush=True)
    cases = pd.concat(results, ignore_index=True)
    cases.to_csv(args.directory / 'cases.csv', index=False, float_format='%.10f')
    summary = aggregate(cases)
    summary.to_csv(args.directory / 'summary.csv', index=False, float_format='%.6f')
    print(summary[summary.months == 240].to_string(index=False))


if __name__ == '__main__':
    main()
