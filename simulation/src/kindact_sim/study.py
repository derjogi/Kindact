"""Reproducible joint uncertainty and matched policy shifts for the community model."""
from dataclasses import replace

import numpy as np
import pandas as pd

from kindact_sim.comparison import Settings, PROFILES, THEORIES, compare, summarize


BOUNDS = dict(
    operating_cost=(100., 500.), infrastructure_cost=(.1, 1.), review_cost=(.1, 1.),
    external_budget=(0., 2000.), sale_probability=(.02, .25), price=(20., 100.),
    reserve_share=(.2, .8), cash_demand=(.01, .25), initial_adoption=(.1, .6),
    strategic_share=(0., .2), merchant_share=(.05, .6), task_fit=(.45, .95),
    recognition=(0., 1.), support=(0., 1.), verification=(.6, 1.), reward=(10., 100.),
    demurrage=(0., .03), daily_cap=(.001, .03), reach=(0., .5),
)
POLICIES = {
    'reference': {},
    'buyer loss': dict(external_budget=0., buy_budget=0., monthly_grant=0.),
    'membership fee': dict(access_fee=2.),
    'allocate 75% to operations': dict(reserve_share=.25),
    'effort rewards': dict(reward_rule='effort'),
    'permanent withdrawal': dict(shock='withdrawal'),
    'disaster': dict(shock='disaster'),
}


def design(base, count):
    """Latin hypercube within stated bounds. Category frequencies are design choices."""
    if type(count) is not int or count < 1:
        raise ValueError('Specify at least one design point')
    rng = np.random.default_rng([base.seed, 615])
    values = {name: lo + (hi - lo) * (rng.permutation(count) + rng.random(count)) / count
              for name, (lo, hi) in BOUNDS.items()}
    for key, levels in dict(profile=list(PROFILES), theory=THEORIES,
                            governance=('equal', 'weighted', 'captured'),
                            network=('local', 'global')).items():
        values[key] = rng.permutation(np.resize(levels, count))
    for i in range(count):
        yield replace(base, seed=base.seed+i, **{k: row[i].item() for k, row in values.items()})


def _recovery(observed, control, start):
    """Months to three successive months at >=95% of the paired unaffected service benefit."""
    ratio_ok = observed.benefit.to_numpy() >= .95 * control.benefit.to_numpy()
    after = ratio_ok[start-1:]
    if len(after) < 3:
        return np.nan
    hits = np.flatnonzero(after[:-2] & after[1:-1] & after[2:])
    return int(hits[0]) if hits.size else np.nan


def study(base=Settings(), count=35):
    """Each point reuses its seed in all policy comparisons. No probabilities of real success."""
    if base.shock != 'none' or base.shock_month + base.shock_duration + 2 > base.months:
        raise ValueError('Use a no-shock baseline with three post-shock observation months')
    summaries = []
    for i, setting in enumerate(design(base, count)):
        control = compare(setting)
        for policy, changes in POLICIES.items():
            settings = replace(setting, **changes)
            frame = control if policy == 'reference' else compare(settings)
            result = summarize(frame)
            result['point'], result['policy'] = i+1, policy
            if policy in ('disaster', 'permanent withdrawal'):
                start = settings.shock_month + (settings.shock_duration if policy == 'disaster' else 0)
                for idx, arm in result.arm.items():
                    a, b = frame.loc[frame.arm == arm], control.loc[control.arm == arm]
                    result.loc[idx, 'recovery_months'] = _recovery(a, b, start)
                    result.loc[idx, 'post_shock_delta'] = (a.benefit - b.benefit)[a.month >= start].sum()
            parameters = {k: getattr(settings, k) for k in (*BOUNDS, 'profile', 'theory', 'governance',
                                                          'network', 'access_fee', 'reward_rule')}
            # Preserve costs incurred separately from the monthly fixed cost assumption.
            summaries.append(result.assign(**{'input_'+k: v for k, v in parameters.items()}))
    return pd.concat(summaries, ignore_index=True)


def screening(results):
    """Descriptive rank correlations across the reference design, not causal estimates."""
    rows = results[(results.policy == 'reference') & (results.arm == 'kindact')]
    metrics = ['operating_gap', 'reserve_change', 'delta_benefit', 'service_ratio', 'gini']
    inputs = ['input_'+k for k in BOUNDS]
    return rows[inputs+metrics].rank().corr().loc[inputs, metrics]
