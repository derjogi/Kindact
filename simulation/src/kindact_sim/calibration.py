"""Fit access parameters on conventional communities only, then freeze for evaluation."""
from dataclasses import replace
from itertools import product

import numpy as np
import pandas as pd

from kindact_sim.community import Community, PROFILES
from kindact_sim.comparison import Settings


# ABS General Social Survey 2025, age 15+. See docs/calibration.md for periods.
# A suburban synthetic profile approximates the national benchmark. Do not mix
# geographic rows into training or treat simulation draws as independent surveys.
REFERENCE = pd.DataFrame([
    ('train', 'Australia 2025', 'suburban', .23, .30),
    ('test', 'Australia 2026', 'suburban', .23, .32),
    ('test', 'Major cities 2025', 'urban', .21, None),
    ('test', 'Outer regional 2025', 'rural', .28, None),
], columns=['split', 'source', 'profile', 'formal_year', 'informal_4weeks'])

TARGETS = ['formal_year', 'informal_4weeks']


def participation(settings):
    """Annual unique helpers and mean monthly helper share, excluding hired services."""
    c = Community(replace(settings, arm='conventional', shock='none', months=12))
    empty = np.zeros(settings.population)
    formal = np.zeros(settings.population, dtype=bool)
    informal = []
    for month in range(1, 13):
        c.step(month, empty, np.full_like(empty, .6), empty, 'none', False)
        formal |= c.formal_this_month
        informal.append(c.informal_this_month.mean())
    return float(formal.mean()), float(np.mean(informal))


def calibrate(settings, targets=None, draws=6, scales=(.5, .75, 1., 1.1, 1.2, 1.3, 1.4, 1.5, 2., 2.5)):
    """Minimise joint RMSE of nonmissing training cells with common seeds per candidate."""
    targets = REFERENCE.copy() if targets is None else targets.copy()
    if (not set(REFERENCE.columns).issubset(targets) or set(targets.split) != {'train', 'test'}
            or not targets.profile.isin(PROFILES).all() or targets.source.isna().any()
            or targets.source.duplicated().any()):
        raise ValueError('Use distinct sources and valid profiles with train and test splits')
    targets[TARGETS] = targets[TARGETS].astype(float)
    obs = targets[TARGETS].to_numpy()
    if np.isnan(obs).all(axis=1).any() or np.any((obs < 0) | (obs > 1)):
        raise ValueError('Provide at least one rate per source, between zero and one')
    if type(draws) is not int or draws < 1 or not scales or not all(np.isfinite(s) and s >= 0 for s in scales):
        raise ValueError('Use positive draws and finite nonnegative scale candidates')

    def predict(row, f, i):
        start = settings.seed + (draws if row.split == 'test' else 0)
        return np.array([participation(replace(settings, seed=start+j, profile=row.profile,
                                              formal_scale=f, informal_scale=i))
                         for j in range(draws)])

    train = list(targets[targets.split == 'train'].itertuples())
    scores = []
    for f, i in product(scales, repeat=2):
        residuals = [predict(row, f, i).mean(axis=0) - [row.formal_year, row.informal_4weeks]
                     for row in train]
        loss = np.sqrt(np.nanmean(np.square(residuals)))
        scores.append((loss, abs(f-1)+abs(i-1), f, i))
    _, _, f, i = min(scores)
    records = []
    for row in targets.itertuples():
        original, fitted = predict(row, 1., 1.), predict(row, f, i)
        for k, measure in enumerate(TARGETS):
            observed = getattr(row, measure)
            if pd.isna(observed):
                continue
            estimates = fitted[:, k]
            records.append(dict(split=row.split, source=row.source, profile=row.profile,
                                measure=measure, observed=observed, original=original[:, k].mean(),
                                fitted=estimates.mean(), gap_pp=100 * (estimates.mean() - observed),
                                p10=np.quantile(estimates, .1), p90=np.quantile(estimates, .9),
                                formal_scale=f, informal_scale=i, draws=draws, population=settings.population,
                                seed=settings.seed + (draws if row.split == 'test' else 0)))
    return pd.DataFrame.from_records(records)
