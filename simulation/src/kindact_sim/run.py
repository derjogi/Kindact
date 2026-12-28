"""Run cadCAD one draw at a time and retain one closing observation per month."""
from math import fsum, isclose

import pandas as pd
from cadCAD.engine import ExecutionMode, ExecutionContext, Executor

from kindact_sim.agent_config import AgentConfig
from kindact_sim.behaviour import retention
from kindact_sim.config import build_experiment
from kindact_sim.policies import agent_decisions
from kindact_sim.state import compute_backing_ratio, exchange_open


def _check_balance(name, actual, expected, state):
    if not isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-7):
        raise ArithmeticError(
            f"{name} mismatch in draw {state['run']}, month {state['timestep']}: "
            f"{actual} vs {expected}")


def _observe(state, params, prior_exits):
    wallets = state['agents']
    if params.get('behavioural_work'):
        signals = state['_policy_signals']
        state.update(retention(wallets, state['timestep'], signals['work_offered'], signals['work_done'],
                               signals=signals),
                     raw_offers=signals['raw_offers'], feasible_offers=signals['feasible_offers'],
                     completed_tasks=state['events_log'][-1]['issues_created'])
    members = [a for a in wallets if not a.exited]
    exits = len(wallets) - len(members)
    balances = fsum(a.balance for a in wallets)
    queued = fsum(entry['amount'] for entry in state['redemption_queue'])
    supply, reserve = state['supply'], state['reserve_fiat']
    summary = state['events_log'][0]
    _check_balance('Wallets', balances, supply, state)
    _check_balance('Issuance', state['total_minted'] - state['total_burned'], supply, state)
    _check_balance('Cash', summary['reserve_before'] + summary['reserve_delta'], reserve, state)
    _check_balance('Queue', summary['unfulfilled_redemptions'], queued, state)
    _check_balance('Credential inventory', len(state['hypercert_portfolio']),
                   state['total_issues_created'], state)
    exited_balance = fsum(a.balance for a in wallets if a.exited)
    state.update(
        n_agents=len(members), n_exited=exits, exited_balance=exited_balance,
        avg_confidence=fsum(a.confidence for a in members) / max(1, len(members)),
        n_panicking=sum(bool(a.is_panicking) for a in members),
        n_dormant=sum(a.activity_level < .1 for a in members),
        avg_acceptance=fsum(a.acceptance_willingness for a in members) / max(1, len(members)),
        avg_activity=fsum(a.activity_level for a in members) / max(1, len(members)),
        total_agent_balance=balances, queued_cc=queued,
        backing_ratio=compute_backing_ratio(reserve, supply),
        exchange_open=exchange_open(supply, reserve, params['reserve_floor'])
                      and params['daily_redemption_cap'] > 0 and params.get('cashout_policy') != 1,
    )
    summary.update(new_exits=exits - prior_exits, exited_balance=exited_balance,
                   n_agents_after=len(members), exchange_open_after=state['exchange_open'])
    return exits


_HISTORY = ('agents', '_policy_signals', 'hypercert_portfolio', 'redemption_queue')


def _compact_decisions(params, substep, history, state):
    # cadCAD has already copied the last closing state into this month's input.
    # Finalise the previous month and release old object references in both
    # substeps. No policy consumes history. Never modify a shared wallet/list.
    if len(history) > 1:
        previous = history[-1]
        _observe(previous[-1], params, history[-2][-1].get('n_exited', 0))
        for stage in previous:
            for column in _HISTORY:
                stage.pop(column)
    return agent_decisions(params, substep, history, state)


def _run_draw(config, compact):
    # cadCAD's local multiprocessing would copy callbacks into workers and
    # retain every draw at once. The model uses copy-on-write snapshots.
    if compact:
        blocks = config.partial_state_update_blocks
        config.partial_state_update_blocks = [
            dict(blocks[0], policies={'agent_decisions': _compact_decisions}), *blocks[1:]]
    context = ExecutionContext(context=ExecutionMode.single_mode,
                               additional_objs={'deepcopy_off': True})
    events, _, _ = Executor(exec_context=context, configs=[config], supress_print=True).execute()
    rows, log = [], []
    exits = 0
    for state in events:
        if state['substep'] != len(config.partial_state_update_blocks):
            continue
        row = dict(state)
        if 'agents' in row:
            _observe(row, config.sim_config['M'], exits)
        exits = row['n_exited']
        log.extend(row['events_log'])
        if compact and 'agents' in row:
            for column in _HISTORY:
                row.pop(column)
        rows.append(row)
    if len(rows) != len(config.sim_config['T']):
        raise RuntimeError("cadCAD returned an incomplete draw")
    if compact:
        rows[-1]['confidences'] = [a.confidence for a in events[-1]['agents'] if not a.exited]
    rows[-1]['events_log'] = log
    return rows


def run_simulation(scenario_name: str, n_runs: int = 1, seed: int = 42,
                   agent_config: AgentConfig | None = None, timesteps: int | None = None,
                   progress_cb=None, *, param_overrides: dict | None = None,
                   compact: bool = False) -> pd.DataFrame:
    """Return one row per (run, month), both numbered from one.

    Each draw's closing row contains its complete step log. The optional
    callback receives (month, horizon) for every draw on the invoking thread.
    Set compact=True to drop object histories while retaining plot data.
    """
    exp = build_experiment(scenario_name, n_runs, seed, agent_config, timesteps, progress_cb,
                           param_overrides=param_overrides)
    rows = []
    for config in exp.configs:
        rows.extend(_run_draw(config, compact))
    return pd.DataFrame.from_records(rows)
