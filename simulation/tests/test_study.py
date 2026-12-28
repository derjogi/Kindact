from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from kindact_sim.comparison import Settings, PROFILES, THEORIES
from kindact_sim.study import BOUNDS, POLICIES, design, study, screening, _recovery


def test_stratified_design():
    points = list(design(Settings(), 35))
    assert points == list(design(Settings(), 35))
    assert {s.profile for s in points} == set(PROFILES)
    assert {s.theory for s in points} == set(THEORIES)
    for k, (lo, hi) in BOUNDS.items():
        assert sorted(int(35 * (getattr(s, k) - lo) / (hi - lo)) for s in points) == list(range(35))


def test_matched_intervention_study():
    base = Settings(population=23, months=6, shock_month=3, shock_duration=1)
    results = study(base, 2)
    assert len(results) == 2 * len(POLICIES) * 3
    assert (results.groupby('point').seed.nunique() == 1).all()
    assert results.query('policy == "buyer loss"').external_cash.sum() == 0
    assert (results.query('policy == "permanent withdrawal" and arm == "conventional"')
            .post_shock_delta == 0).all()
    assert set(screening(results).index) == {'input_'+name for name in BOUNDS}
    with pytest.raises(ValueError):
        study(replace(base, months=4))


def test_recovery_requires_three_consecutive_months():
    control = pd.DataFrame({'benefit': [100] * 6})
    observed = pd.DataFrame({'benefit': [100, 100, 90, 95, 98, 97]})
    assert _recovery(observed, control, 2) == 2
    assert np.isnan(_recovery(observed, control, 5))
