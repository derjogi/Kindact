"""Fixed assumptions across policies. Compare the operating and payout constraints."""
from dataclasses import replace
import sys

import pandas as pd

from kindact_sim.comparison import Settings, compare, summarize
from kindact_sim.feasibility import funding_window


def experiment():
    # The access multipliers are the frozen fit in docs/community-calibration.csv.
    s = Settings(population=250, months=36, seed=5000, formal_scale=1.2, informal_scale=1.1)
    changes = {
        'reference': {}, 'no buyers': dict(external_budget=0.),
        '75% to operations': dict(reserve_share=.25),
        '75% to reserve': dict(reserve_share=.75),
        'member fee USD 2': dict(access_fee=2.),
        'member fee USD 2 without buyers': dict(access_fee=2., external_budget=0.),
        'reduced cash demand': dict(cash_demand=.02),
        'fee and 75% to reserve': dict(access_fee=2., reserve_share=.75),
        'smaller launch': dict(initial_supply=50000., initial_reserve=10000., gate=20000.),
        'smaller launch with fee': dict(initial_supply=50000., initial_reserve=10000., gate=20000.,
                                        access_fee=2., reserve_share=.75),
        'smaller launch with fee and buyer loss': dict(
            initial_supply=50000., initial_reserve=10000., gate=20000., access_fee=2.,
            reserve_share=.75, shock='funding_loss', shock_month=13, shock_duration=12),
        'no redemption': dict(redemption='never'),
        'no opening funds': dict(launch='empty', initial_runway=0.),
        'temporary funding loss': dict(shock='funding_loss', shock_month=13, shock_duration=12),
    }
    for label, kwargs in changes.items():
        settings = replace(s, **kwargs)
        monthly = compare(settings, draws=10)
        out = summarize(monthly).query('arm == "kindact"')
        joined = out.merge(funding_window(monthly, settings), on='draw', validate='one_to_one')
        yield dict(policy=label, draws=len(joined), solvent=joined.solvent.sum(),
                   sustainable=joined.sustainable.sum(), feasible_split=joined.feasible.sum(),
                   coverage=joined.coverage.median(), gap_usd=joined.operating_gap.median(),
                   reserve_change_usd=joined.reserve_change.median(),
                   extra_sales_min_usd=joined.extra_sales_lower_bound_usd.median(),
                   queue_cc=joined.queue.median(), months_closed=joined.exchange_blocked.median(),
                   active=joined.active.median(), benefit_vs_coordination=joined.vs_coordination_benefit.median())


if __name__ == '__main__':
    pd.DataFrame(experiment()).to_csv(sys.stdout, index=False, float_format='%.4f')
