"""Check an exploratory launch bundle against wider assumptions and longer horizons."""
from dataclasses import replace
import sys

import pandas as pd

from kindact_sim.comparison import Settings, compare, summarize
from kindact_sim.study import design


def stress():
    base = Settings(population=250, months=36, seed=42)
    launch = dict(initial_supply=50000., initial_reserve=10000., gate=20000.,
                  access_fee=2., reserve_share=.75)
    for case in ('joint uncertainty', '20 years', '20 years without buyers'):
        if case == 'joint uncertainty':
            settings = design(base, 35)
        else:
            settings = [replace(base, seed=5000+i, months=240, formal_scale=1.2, informal_scale=1.1,
                                external_budget=0. if 'without' in case else base.external_budget)
                        for i in range(10)]
        for s in settings:
            monthly = compare(replace(s, **launch))
            summary = summarize(monthly).query('arm == "kindact"').iloc[0]
            path = monthly.query('arm == "kindact"')
            last = path.tail(12)
            yield dict(case=case, seed=s.seed, profile=s.profile, months=s.months,
                       solvent=summary.solvent, sustainable=summary.sustainable, coverage=summary.coverage,
                       reserve_change_usd=summary.reserve_change, closing_queue_cc=summary.queue,
                       availability=summary.availability_ratio, benefit_vs_coordination=summary.vs_coordination_benefit,
                       last_year_gap_usd=(last.operating_cost-last.operating_revenue).sum(),
                       last_year_reserve_change_usd=last.reserve.iloc[-1]-path.reserve.iloc[-13])


if __name__ == '__main__':
    pd.DataFrame(stress()).to_csv(sys.stdout, index=False, float_format='%.6f')
