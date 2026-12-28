from math import fsum

import pandas as pd
import pytest

from kindact_sim.agent_config import AgentConfig
from kindact_sim.config import initial_state
from kindact_sim.run import run_simulation, _check_balance
from kindact_sim.scenarios import SCENARIOS
from kindact_sim.state import compute_exchange_rate


@pytest.mark.parametrize('name', SCENARIOS)
def test_all_presets_reconcile_every_month(name):
    df = run_simulation(name, seed=42, timesteps=36)
    assert list(df.timestep) == list(range(1, 37))
    log = df.iloc[-1].events_log
    assert [entry['timestep'] for entry in log] == list(df.timestep)
    supply = SCENARIOS[name].params['initial_supply']
    cash = SCENARIOS[name].params['initial_reserve']
    pending = 0.
    for row, e in zip(df.itertuples(), log):
        assert min(row.supply, row.reserve_fiat, row.queued_cc) >= 0
        assert e['supply_before'] == pytest.approx(supply)
        assert e['reserve_before'] == pytest.approx(cash)
        supply += e['work_minting'] + e['fraud_minting'] + e['reserve_mint_cc']
        supply -= (e['demurrage_burn'] + e['access_fee_burn'] + e['transaction_fee_burn']
                   + e['hypercert_cc_burn'] + e['redemptions'])
        cash += (e['reserve_in_market'] + e['reserve_in_community'] + e['reserve_in_purchases']
                 - e['reserve_out_redemptions'])
        pending += e['new_redemptions'] - e['queue_decay'] - e['redemptions']
        wallets = {a.id: a.balance for a in row.agents}
        assert len(wallets) == row.n_agents + row.n_exited
        assert min(wallets.values()) >= 0
        for claim in row.redemption_queue:
            assert 0 < claim['amount'] <= wallets[claim['agent_id']]
        assert row.supply == pytest.approx(fsum(wallets.values()), abs=1e-7)
        assert row.supply == pytest.approx(row.total_minted - row.total_burned, abs=1e-7)
        assert row.supply == pytest.approx(supply, abs=1e-7)
        assert row.reserve_fiat == pytest.approx(cash, abs=1e-7)
        assert row.queued_cc == pytest.approx(pending, abs=1e-7)
        assert row.exchange_rate == pytest.approx(compute_exchange_rate(cash, supply, row.r_target))
        assert e['hc_sold_total'] == sum(h.sold for h in row.hypercert_portfolio)
        assert e['n_agents'] + e['new_joined'] - e['new_exits'] == row.n_agents

    if name == 'bank_run':
        assert sum(e['confidence_shock'] for e in log) == .7
        assert 0 < log[0]['redemptions'] < log[0]['desired_redemptions']
    if name == 'below_floor':
        assert log[0]['floor_paused'] and log[0]['redemptions'] == 0
    if name == 'near_gate':
        assert 0 < log[0]['redemption_days'] < 30
    if name == 'maturity_run':
        assert log[0]['redemptions'] > 0
    if name == 'whale_dump':
        assert log[15]['whale_requested_cc'] > 0
        assert sum(e['whale_dump'] for e in log) == 1
    if name == 'exit_wave':
        assert log[9]['exit_requests'] == int(.2 * log[9]['n_agents'])
        # An open exchange may pay every departing wallet in full.
        departing = df.iloc[9]._policy_signals['leaving']
        pending = {c['agent_id']: c['amount'] for c in df.iloc[9].redemption_queue}
        for a in df.iloc[9].agents:
            if a.id in departing:
                assert a.exited and a.balance == pytest.approx(pending.get(a.id, 0))
        blocked = run_simulation(name, seed=42, timesteps=10,
                                 param_overrides={'daily_redemption_cap': 0})
        assert blocked.iloc[-1].events_log[9]['exited_balance'] > 0
    if name == 'stagnation':
        assert all(e['new_joined'] == 0 for e in log[14:23])
    if name == 'no_buyers':
        assert not any(e['reserve_in_hypercerts'] or e['reserve_in_purchases'] for e in log)
    if name in ('buyer_exit', 'compound'):
        assert all(e['hc_sold_count'] == 0 for e in log[12:])
    if name == 'compound':
        assert log[12]['confidence_shock'] == .75


@pytest.mark.parametrize('stress,control,start', [
    ('fraud_wave', 'bootstrap', 8), ('hypercert_crash', 'funded_reference', 12),
    ('stagnation', 'bootstrap', 15), ('whale_dump', 'funded_reference', 16),
])
def test_control_matches_until_shock(stress, control, start):
    def trace(name):
        return run_simulation(name, timesteps=start + 4, compact=True).iloc[-1].events_log
    experiment, reference = trace(stress), trace(control)
    assert experiment[:start-1] == reference[:start-1]
    assert experiment[start-1:] != reference[start-1:]


def test_reproducible_draws_and_compact_mode():
    progress = []
    first = run_simulation('bank_run', n_runs=3, timesteps=9,
                           progress_cb=lambda month, total: progress.append((month, total)))
    assert progress == [(i, 9) for i in range(1, 10)] * 3
    assert first.groupby('run').supply.last().nunique() == 3
    repeat = run_simulation('bank_run', n_runs=3, timesteps=9, compact=True)
    pd.testing.assert_frame_equal(first[repeat.columns.drop('confidences')],
                                  repeat.drop(columns='confidences'))
    for _, draw in repeat.groupby('run'):
        assert len(draw.iloc[-1].confidences) == draw.iloc[-1].n_agents
        assert draw.iloc[-1].events_log[0]['confidence_shock'] == .7
    single = run_simulation('bank_run', timesteps=9, compact=True)
    pd.testing.assert_frame_equal(single, repeat.iloc[:9])


def test_price_controls_and_purchase_override_are_effective():
    params = dict(hypercert_sale_prob=500., hypercert_min_price=10., hypercert_max_price=10.,
                  hypercert_no_sale_months=0, hypercert_budget=1e7, community_buyer_multiplier=0.)
    def income(price, config=None):
        trace = run_simulation('funded_reference', timesteps=2, agent_config=config,
                               param_overrides=dict(params, hypercert_min_price=price,
                                                    hypercert_max_price=price))
        return trace.iloc[-1].events_log[1]
    low, high = income(10.), income(20.)
    assert low['reserve_in_market'] > 0
    assert high['reserve_in_market'] == pytest.approx(2 * low['reserve_in_market'])
    off = income(10., AgentConfig.load('69NoPurchases.json'))
    assert off['reserve_in_hypercerts'] == off['reserve_in_purchases'] == 0
    assert SCENARIOS['funded_reference'].params['hypercert_min_price'] == 100.


@pytest.mark.parametrize('kwargs', [
    {'n_runs': 0}, {'seed': -1}, {'timesteps': 0}, {'timesteps': 1.5},
    *[{'param_overrides': settings} for settings in [
        {'hypercert_avg_price': 5}, {'r_target': 0}, {'demurrage_rate': 1.01},
        {'days_per_month': 0}, {'hypercert_no_sale_months': 1.5},
        {'hypercert_max_price': 1}, {'initial_supply': -1}, {'initial_reserve': float('nan')},
    ]],
])
def test_invalid_settings_rejected(kwargs):
    with pytest.raises(ValueError):
        run_simulation('bootstrap', **kwargs)


def test_opening_supply_needs_owners_and_mismatches_are_fatal():
    with pytest.raises(ValueError):
        initial_state(0, None, SCENARIOS['funded_reference'].params, 42)
    with pytest.raises(ArithmeticError, match='draw 2, month 3'):
        _check_balance('Wallets', 200, 201, dict(run=2, timestep=3))


def test_incomplete_engine_output_rejected(monkeypatch):
    from kindact_sim.run import Executor
    monkeypatch.setattr(Executor, 'execute', lambda self: ([], None, None))
    with pytest.raises(RuntimeError, match='incomplete'):
        run_simulation('bootstrap')
