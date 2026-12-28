"""Portable, versioned dashboard snapshots. Never infer run settings from live widgets."""
from dataclasses import asdict
from copy import deepcopy
import gzip
import json
from math import isfinite
from pathlib import Path

import pandas as pd

from kindact_sim.agent_config import AgentConfig, local_path
from kindact_sim.config import _validate
from kindact_sim.scenarios import CASH_DEFAULTS, SCENARIOS, WORK_DEFAULTS, _DEFAULT_PARAMS
from kindact_sim.types import Phase

RESULTS = Path(__file__).resolve().parents[2] / "results"


def snapshot(df, params, agent_config):
    return {'version': 1, 'params': deepcopy(params), 'agent_config': asdict(agent_config), 'df': df}


def save_result(directory: Path, label: str, result: dict) -> Path:
    if not label.strip():
        raise ValueError('Enter a result name')
    path = local_path(directory, label + '.json.gz', '.gz')
    # Convert the scalar DataFrame, per-run logs and final confidence samples.
    # NaN in the non-terminal rows of the sample column becomes JSON null.
    frame = result['df'].copy()
    frame['phase'] = frame.phase.map(lambda phase: phase.value)
    # Preserve small fractional amounts and avoid serialising Python objects.
    frame['confidences'] = frame.confidences.map(lambda x: x if isinstance(x, list) else None)
    payload = json.dumps({**result, 'df': frame.to_dict('records')}, allow_nan=False)
    directory.mkdir(exist_ok=True, parents=True)
    with path.open('xb') as raw:
        with gzip.open(raw, 'wt', encoding='utf-8') as stream:
            stream.write(payload)
    return path


def load_result(path: Path) -> dict:
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        result = json.load(stream)
    if not isinstance(result, dict) or result.get('version') != 1:
        raise ValueError('Unsupported result version')
    AgentConfig(**result['agent_config'])
    df = pd.DataFrame.from_records(result['df'])
    params = result['params']
    n, months = params['n_runs'], params['timesteps']
    settings = params['param_overrides']
    if set(settings) == _DEFAULT_PARAMS.keys() - WORK_DEFAULTS.keys():
        settings.update(WORK_DEFAULTS, behavioural_work=0, cashout_policy=0)
    elif set(settings) == _DEFAULT_PARAMS.keys() - CASH_DEFAULTS.keys():
        settings.update(CASH_DEFAULTS, cashout_policy=0)
    if (params['scenario_name'] not in SCENARIOS or set(settings) != set(_DEFAULT_PARAMS)
            or type(n) is not int or not 1 <= n <= 100
            or type(months) is not int or not 1 <= months <= 240
            or type(params['seed']) is not int or not 0 <= params['seed'] < 2**53):
        raise ValueError('Invalid simulation settings')
    _validate(settings)
    if type(settings['growth_rate']) is not int or settings['growth_rate'] > 200 or settings['r_target'] < 1:
        raise ValueError('Settings outside dashboard range')
    metrics = ('supply', 'reserve_fiat', 'queued_cc', 'backing_ratio', 'exchange_rate',
               'n_agents', 'avg_confidence', 'n_panicking', 'avg_activity', 'avg_acceptance')
    if (len(df) != n * months or list(zip(df.run, df.timestep)) != [
            (r, t) for r in range(1, n+1) for t in range(1, months+1)]
            or not all(isfinite(x) and x >= 0 for key in metrics for x in df[key])
            or not all(type(x) is bool for x in df['exchange_open'])):
        raise ValueError('Incomplete simulation result')
    df['phase'] = df['phase'].map(Phase)
    required = {'new_redemptions', 'redemptions', 'queue_decay', 'reserve_in_hypercerts',
                'hc_sold_count', 'hypercert_cc_burn', 'agent_types', 'notable_events',
                'panicking_by_type', 'event', 'timestep'}
    for row in df.iloc[months-1::months].itertuples():
        if (len(row.events_log) != months or len(row.confidences) != row.n_agents
                or any(not required <= e.keys() or e['timestep'] != i
                       for i, e in enumerate(row.events_log, 1))):
            raise ValueError('Incomplete draw log')
    result['df'] = df
    return result
