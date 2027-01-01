"""Reproduce the short and long launch studies, fee sensitivity and contract tests."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import pandas as pd

from kindact_sim.comparison import Settings, compare, summarize
from kindact_sim.feasibility import monthly_contract
from kindact_sim.study import design
from scripts.study_access import smaller_launch

GROUPS = ('suburban', 'wide', 'long', 'fresh', 'stretch', 'launch', 'fees')


def points(group):
    if group in ('suburban', 'long', 'fresh'):
        seeds = range(5010, 5040) if group == 'fresh' else range(5000, 5010)
        for seed in seeds:
            yield Settings(seed=seed, months=36 if group == 'suburban' else 240,
                           formal_scale=1.2, informal_scale=1.1)
    else:
        yield from design(Settings(seed=42, shock_month=19, months=240 if group == 'stretch' else 36), 35)


def variants(group, s):
    if group == 'fees':
        yield 'fee-free', s
        for name, strength in [('no deterrence', 0.), ('half deterrence', .5),
                               ('as written', 1.), ('double deterrence', 2.)]:
            yield name, replace(s, access_fee=2., fee_deterrence=strength)
        return
    if group == 'launch':
        # Approximate the no-cash-out launch. No fiat income from burning CC.
        empty = replace(s, launch='empty', redemption='never', fee_rate=0., reserve_share=1.)
        held = replace(empty, external_budget=0.)
        operations = replace(empty, reserve_share=0.)
        yield 'PRD cash proxy', held
        yield 'equal coordination cost', replace(held, coordination_cost_share=1.)
        yield 'sell to reserve', empty
        yield 'sell to operations', operations
        yield 'sell to operations half cost', replace(operations, operating_cost=s.operating_cost/2)
        yield 'no fiat fee with sales', replace(s, fee_rate=0., reserve_share=1.)
        yield 'no cash fee USD 2', replace(held, access_fee=2.)
        yield 'no cash fee USD 2 and sales', replace(operations, access_fee=2.)
        yield 'no cash fee USD 1 and sales', replace(operations, access_fee=1.)
        return
    candidate = smaller_launch(s)
    unlocked = replace(candidate, gate=0.)
    yield 'candidate', candidate
    yield 'no gate', unlocked
    if group == 'fresh':
        return
    yield 'no gate no buyers', replace(unlocked, external_budget=0.)
    yield 'no daily cap', replace(candidate, daily_cap=1.)
    yield 'promised', replace(candidate, redemption='promised')
    yield 'no gate half price', replace(unlocked, price=s.price/2)
    yield 'no gate no fee', replace(unlocked, access_fee=0.)
    yield 'no gate half cost', replace(unlocked, operating_cost=s.operating_cost/2)
    yield 'no gate 1 USD', replace(unlocked, access_fee=1.)
    if group == 'stretch':
        yield 'reference', s
        yield 'no gate 1 USD half cost', replace(unlocked, operating_cost=s.operating_cost/2, access_fee=1.)
        yield 'no gate 2x budget', replace(unlocked, external_budget=s.external_budget*2)
        yield 'no gate 90% reserve', replace(unlocked, reserve_share=.9)
        yield 'no gate 50% reserve', replace(unlocked, reserve_share=.5)
        return
    yield 'no buyers candidate', replace(candidate, external_budget=0.)
    yield '2x budget', replace(candidate, external_budget=s.external_budget*2)
    yield 'half price', replace(candidate, price=s.price/2)
    yield 'zero reward', replace(candidate, reward=0.)
    yield 'no decay', replace(candidate, demurrage=0.)
    if group == 'long':
        return
    yield 'reference', s
    yield 'no buyers', replace(s, external_budget=0.)
    yield '75% operations', replace(s, reserve_share=.25)
    yield 'fee', replace(s, access_fee=2.)
    yield 'smaller', replace(s, initial_supply=50_000., initial_reserve=10_000., gate=20_000.)
    yield 'reference no gate', replace(s, gate=0.)
    yield 'reference promised', replace(s, redemption='promised')
    yield 'reference no fraud', replace(s, strategic_share=0.)
    yield 'reference no cash', replace(s, redemption='never')
    yield 'reference 2x budget', replace(s, external_budget=s.external_budget*2)
    yield 'reference 2x price', replace(s, price=s.price*2)
    yield 'reference no cap', replace(s, daily_cap=1.)
    if group == 'suburban':
        loss = {'shock': 'funding_loss', 'shock_month': 13, 'shock_duration': 12}
        yield '75% reserve', replace(s, reserve_share=.75)
        yield 'fee without buyers', replace(s, access_fee=2., external_budget=0.)
        yield 'reduced cash demand', replace(s, cash_demand=.02)
        yield 'fee 75% reserve', replace(s, access_fee=2., reserve_share=.75)
        yield 'candidate loss', replace(candidate, **loss)
        yield 'no opening funds', replace(s, launch='empty', initial_runway=0.)
        yield 'temporary loss', replace(s, **loss)


def evaluate(job):
    group, name, s = job
    monthly = compare(s)
    summary = summarize(monthly).set_index('arm')
    row = summary.loc['kindact']
    result = {'group': group, 'policy': name, 'seed': s.seed, 'profile': s.profile, 'months': s.months}
    for field in ('solvent', 'sustainable', 'sustainable_daily', 'operating_cost', 'operating_gap',
                  'coverage', 'reserve_change', 'cash_paid', 'sales_usd', 'fees_usd', 'open_days',
                  'availability_ratio', 'daily_availability_ratio', 'service_ratio', 'queue', 'active',
                  'benefit', 'recipient_benefit_low_income', 'vs_coordination_benefit', 'delta_benefit',
                  'resolved', 'first_shortfall', 'vs_coordination_resolved', 'reserve_breach',
                  'unfunded_cost', 'reserve_transfer_usd'):
        result[field] = row[field]
    for arm in ('coordination', 'kindact'):
        costs = monthly.loc[monthly.arm == arm, 'operating_cost']
        result[arm+'_contract'] = monthly_contract(costs, s.initial_runway)
        result[arm+'_first_90_days'] = costs.iloc[:3].sum()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--groups', choices=GROUPS, nargs='+', default=GROUPS)
    parser.add_argument('--directory', type=Path, default=Path('results/launch'))
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    args.directory.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(args.workers) as pool:
        for group in args.groups:
            jobs = ((group, name, cfg) for point in points(group) for name, cfg in variants(group, point))
            rows = pd.DataFrame(pool.map(evaluate, jobs))
            rows.to_csv(args.directory / f'{group}.csv', index=False, float_format='%.10f')
            print(group, len(rows), 'matched comparisons', flush=True)


if __name__ == '__main__':
    main()
