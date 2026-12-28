import pandas as pd
import pytest

from kindact_sim.calibration import REFERENCE, calibrate, participation
from kindact_sim.comparison import Settings


def test_baseline_periods_and_frozen_parameters():
    s = Settings(population=50, seed=3)
    assert participation(s) == participation(Settings(population=50, seed=3, reward=0, shock='disaster'))
    assert participation(Settings(formal_scale=0, informal_scale=0)) == (0., 0.)
    a = calibrate(s, draws=1, scales=(.5, 1.5))
    targets = REFERENCE.copy()
    targets.loc[targets.split == 'test', 'formal_year'] = .99
    b = calibrate(s, targets, draws=1, scales=(.5, 1.5))
    assert set(a[a.split == 'train'].seed).isdisjoint(a[a.split == 'test'].seed)
    assert len(a) == 6 and a.fitted.between(0, 1).all()
    pd.testing.assert_frame_equal(a.drop(columns=['gap_pp', 'observed']), b.drop(columns=['gap_pp', 'observed']))


@pytest.mark.parametrize('bad', [-.1, 1.1, float('inf')])
def test_bad_benchmark(bad):
    with pytest.raises(ValueError):
        calibrate(Settings(), REFERENCE.assign(formal_year=bad))
