"""The offline explorer must compare complete, paired groups of towns."""
import pandas as pd
import pytest

from scripts.build_explorer import BUYERS, FIELDS, records, select


@pytest.mark.parametrize('seeds', [[10], [10, 10], [10, 12], [10, 11, 11]])
def test_missing_or_unpaired_towns(seeds):
    rows = pd.DataFrame({'policy': 'candidate', 'seed': seeds})
    with pytest.raises(ValueError, match='Incomplete or duplicated'):
        select(rows, 'candidate', range(10, 12))


def test_monthly_pass_can_fail_daily_access():
    row = dict.fromkeys(FIELDS | BUYERS, 0)
    row.update(policy='annual', seed=11, profile='suburban', months=240, coverage=1.,
               unfunded_cost=0., reserve_breach=0, sustainable=True, solvent=True,
               sustainable_daily=False, availability_ratio=.95, daily_availability_ratio=.9,
               service_ratio=1., renewal_attempts=14, renewals=13, first_sales=18)
    rows = pd.DataFrame([row, dict(row, seed=10), dict(row, policy='other')])
    selected = select(rows, 'annual', range(10, 12))
    a, b = records(selected, buyers=True)
    assert (a['seed'], b['seed']) == (10, 11)
    assert a['sustainable'] and not a['daily'] and a['closed'] == 12
    assert (a['first'], a['due'], a['repeat']) == (18, 14, 13)
    assert 'due' not in records(selected)[0]
    with pytest.raises(ValueError, match='Missing financial data'):
        records(selected.assign(coverage=float('nan')))
    with pytest.raises(ValueError, match='Inconsistent financial screen'):
        records(selected.assign(unfunded_cost=10.))
