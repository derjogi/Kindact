"""Summarise changes against each policy's own matched baseline for Kindact."""
import argparse
from pathlib import Path

import pandas as pd


def paired(draws):
    full = draws[draws.arm == 'kindact'].set_index(['policy', 'point']).sort_index()
    base = full.loc['reference']
    for policy, paths in full.groupby(level='policy'):
        paths = paths.droplevel('policy')
        if not paths.index.equals(base.index) or not paths.seed.equals(base.seed):
            raise ValueError(f'Unmatched paths in {policy}')
        for name in ('operating_gap', 'reserve_change', 'coverage', 'service_ratio', 'open_months',
                     'benefit', 'vs_coordination_benefit', 'active', 'poor_cashout_cc', 'poor_rewards',
                     'rich_cashout_cc', 'poor_decay', 'volunteer_hours', 'paid_hours', 'gini'):
            changes = paths[name] - base[name]
            yield dict(policy=policy, measure=name, paths=len(paths),
                       median_reference=base[name].median(), median_policy=paths[name].median(),
                       median_change=changes.median(), p10=changes.quantile(.1), p90=changes.quantile(.9),
                       increased=int((changes > 0).sum()), decreased=int((changes < 0).sum()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=Path('results/study'))
    path = parser.parse_args().directory
    rows = pd.read_csv(path/'draws.csv')
    pd.DataFrame(paired(rows)).to_csv(path/'paired.csv', index=False, float_format='%.4f')
