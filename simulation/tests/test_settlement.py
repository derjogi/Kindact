"""Accounting and event regressions for the two cadCAD state update blocks."""
from copy import deepcopy
from math import fsum

import pytest

from kindact_sim import mechanisms
from kindact_sim.policies import agent_decisions
from kindact_sim.scenarios import SCENARIOS
from kindact_sim.settlement import settle_redemptions
from kindact_sim.state import build_genesis_state, compute_exchange_rate, compute_phase
from kindact_sim.types import Agent, AgentType, Hypercert


def economy(*agents, reserve=0.0, decay=0.01):
    state = build_genesis_state(0)
    supply = fsum(a.balance for a in agents)
    state.update(agents=list(agents), supply=supply, total_minted=supply,
                 demurrage_rate=decay, reserve_fiat=reserve,
                 phase=compute_phase(supply, reserve, state['r_target']),
                 exchange_rate=compute_exchange_rate(reserve, supply, state['r_target']))
    return state


def step(s, **overrides):
    params = dict(SCENARIOS['bootstrap'].params, issues_per_user_month=0.0, growth_rate=0,
                  access_fee_fraction=0.0, hypercert_sale_prob=0, community_buyer_multiplier=0)
    params.update(overrides)
    before = deepcopy(s)
    f = agent_decisions(params, 1, [], s)
    stage = dict(s, timestep=s['timestep'] + 1)
    for fn in (mechanisms.update_supply, mechanisms.update_reserve, mechanisms.update_total_minted,
               mechanisms.update_total_burned, mechanisms.update_total_issues,
               mechanisms.update_hypercerts, mechanisms.store_policy_signals):
        key, value = fn(params, 1, [], s, f)
        stage[key] = value
    final = dict(stage)
    for fn in (mechanisms.update_phase, mechanisms.update_exchange_rate,
               mechanisms.update_agents, mechanisms.update_redemption_queue):
        key, value = fn(params, 2, [], stage, {})
        final[key] = value
    assert before == s
    assert final['supply'] == pytest.approx(fsum(a.balance for a in final['agents']), abs=1e-8)
    assert final['supply'] == pytest.approx(final['total_minted'] - final['total_burned'], abs=1e-8)
    assert final['reserve_fiat'] == pytest.approx(
        s['reserve_fiat'] + f['reserve_purchases'] + f['hypercert_fiat_sales']
        - f['reserve_out_redemptions'], abs=1e-8)
    return final, f


def test_daily_cap_reprices_and_fills_pro_rata():
    requests = {1: 100_000, 3: 300_000}
    result = settle_redemptions(requests, {}, 1, 500_000, 120_000, 1_000_000)
    assert result['redemption_days'] == 30
    assert result['reserve_out_redemptions'] == pytest.approx(120_000 * (1 - 0.99**30))
    fills = result['redemption_fills']
    assert 0 < fills[1] < requests[1]
    assert fills[3] == pytest.approx(3 * fills[1])
    assert result['reserve_out_redemptions'] != pytest.approx(
        result['redemptions'] * compute_exchange_rate(120_000, 500_000, 1_000_000))
    reverse = settle_redemptions(dict(reversed(requests.items())), {}, 1, 500_000, 120_000, 1_000_000)
    assert reverse['redemption_fills'] == fills


def test_no_fiat_gate_and_daily_supply_recheck():
    # 5% backing itself is eligible. A day's above-backing quote can take us
    # below the floor, making the following days ineligible.
    at_floor = settle_redemptions({1: 150_000}, {}, 1, 300_000, 15_000, 1_000_000)
    assert at_floor['redemption_days'] == 1
    assert at_floor['reserve_out_redemptions'] == pytest.approx(150)
    assert at_floor['floor_paused']
    near_gate = settle_redemptions({1: 90_000}, {}, 1, 100_010, 20_000, 1_000_000)
    assert near_gate['redemption_days'] == 1
    assert near_gate['reserve_out_redemptions'] == pytest.approx(200)
    assert not near_gate['floor_paused']


def test_floor_locks_wallet_decays_without_requeue_and_recovers():
    state = economy(Agent(8, AgentType.PANICKER, 3_000_000, is_panicking=True), reserve=120_000)
    state, first = step(state)
    assert first['new_redemptions'] == 2_970_000
    for _ in range(5):
        state, flows = step(state, access_fee_fraction=1, access_fee_amount=5_000_000)
        assert flows['access_fee_burn'] == flows['new_redemptions'] == 0.0
        assert flows['redemptions'] == 0
        assert flows['floor_paused']
        assert state['redemption_queue'] == [
            {'agent_id': 8, 'amount': state['agents'][0].balance, 'timestep': 1}]
    assert state['agents'][0].balance == pytest.approx(3_000_000 * 0.99**6)
    # Recovery with a lower governance floor. The old claim is served even
    # though the original participant no longer submits fresh requests.
    state, flows = step(state, reserve_floor=0.03)
    assert flows['new_redemptions'] == 0
    assert flows['redemptions'] > 0
    assert state['agents'][0].total_redeemed == pytest.approx(flows['redemptions'])
    assert state['agents'][0].fiat_redeemed == pytest.approx(flows['reserve_out_redemptions'])


def test_exit_wallet_preserves_pending_and_fully_settles_after_recovery():
    state = economy(Agent(2, AgentType.CONTRIBUTOR, 5_000),
                    Agent(3, AgentType.MERCHANT, 295_000, exited=True), reserve=10_000)
    state, flows = step(state, _exit_fraction=1.0)
    assert flows['exit_requests'] == 1
    assert all(a.exited for a in state['agents'])
    assert state['redemption_queue'][0]['amount'] == 4950
    state, flows = step(state, reserve_floor=.03, issues_per_user_month=100)
    assert state['redemption_queue'] == []
    assert state['agents'][0].balance == 0
    assert state['agents'][1].balance == pytest.approx(295_000 * .99**2)
    assert flows['redemptions'] == pytest.approx(4950 * .99)
    assert flows['work_minting'] == 0


def test_rejects_duplicate_and_unfunded_claims():
    s = economy(Agent(0, AgentType.CONTRIBUTOR, 1_000))
    s['redemption_queue'] = [{'agent_id': 0, 'amount': 1_001, 'timestep': 1}]
    with pytest.raises(ValueError, match='claim'):
        step(s)
    s['redemption_queue'] = [{'agent_id': 0, 'amount': 1, 'timestep': 1}] * 2
    with pytest.raises(ValueError, match='claim'):
        step(s)


def test_merchant_requires_funded_payer_and_trade_burn_reconciles():
    merchant = Agent(1, AgentType.MERCHANT)
    _, empty = step(economy(merchant))
    assert empty['trade_count'] == 0
    assert empty['agent_updates'] == [(1, 0.0)]
    state = economy(Agent(0, AgentType.CONTRIBUTOR, 1.0), merchant)
    paid, flows = step(state, transaction_fee_rate=.1)
    assert flows['trade_count'] == 1
    amount = flows['trade_volume_cc']
    assert 0 < amount <= .99
    assert paid['agents'][0].balance == pytest.approx(.99 - amount)
    assert paid['agents'][1].balance == pytest.approx(.9 * amount)
    assert paid['total_burned'] == pytest.approx(.01 + .1 * amount)
    assert paid['_policy_signals']['transfers'] == [(0, 1, amount, amount * .1)]


def test_fees_and_cashouts_cannot_double_spend_wallet():
    state = economy(Agent(0, AgentType.PANICKER, 10.0, is_panicking=True),
                    Agent(1, AgentType.CONTRIBUTOR, 200_000, exited=True), reserve=50_000)
    updated, flows = step(state, access_fee_fraction=1.0)
    assert flows['access_fee_burn'] == 9.9
    assert flows['desired_redemptions'] == flows['redemptions'] == 0
    assert updated['agents'][0].balance == 0


def test_whale_consolidates_existing_unlocked_cc():
    agents = [Agent(i, AgentType.CONTRIBUTOR, 25_000) for i in range(10)]
    state = economy(*agents, reserve=50_000)
    state, flows = step(state, _whale_dump={'pct_supply': .15}, days_per_month=1, worker_cashout=0)
    assert flows['whale_requested_cc'] == pytest.approx(250_000 * .99 * .15)
    assert flows['whale_redeemed_cc'] == pytest.approx(flows['redemptions'])
    assert flows['reserve_out_redemptions'] == pytest.approx(500)
    assert len(state['redemption_queue']) == 1
    claim = state['redemption_queue'][0]
    assert claim['agent_id'] == flows['whale_id'] == 0
    assert fsum(flows['whale_transfers'].values()) == pytest.approx(
        flows['whale_requested_cc'] - 25_000 * .99)
    assert state['agents'][0].balance == claim['amount']
    assert all(a.balance < 25_000 * .99 for a in state['agents'][1:])


def test_shocks_apply_without_mutating_previous_snapshot():
    state = economy(Agent(1, AgentType.CONTRIBUTOR, 150_000),
                    Agent(2, AgentType.SPECULATOR, 150_000), reserve=30_000)
    updated, flows = step(state, _confidence_shock=1.0, days_per_month=1)
    assert flows['panicking'] == {1, 2}
    assert [a.fiat_redeemed for a in updated['agents']] == pytest.approx([150, 150])
    assert all(a.confidence < .5 for a in updated['agents'])
    assert flows['reserve_purchases'] == 0


def test_finite_speculative_capital_premium_and_opportunity_cost():
    state = economy(Agent(0, AgentType.SPECULATOR, 200_000, confidence=.95), reserve=40_000)
    updated, flows = step(state, speculator_budget=1.0, buy_premium=.1)
    assert flows['reserve_purchases'] == updated['agents'][0].fiat_spent == 1.0
    assert flows['reserve_mint_cc'] == pytest.approx(1 / (state['exchange_rate'] * 1.1))
    _, next_flows = step(updated, speculator_budget=1.0)
    assert next_flows['reserve_purchases'] == 0.0
    _, expensive = step(state, risk_free_rate=1.0)
    assert expensive['reserve_purchases'] == 0.0
    assert expensive['redemptions'] > 0
    _, paused = step(state, reserve_floor=.3)
    assert paused['reserve_purchases'] == 0.0


def test_credential_issuance_independent_of_cc_pay_and_fraud():
    state = economy(Agent(1, AgentType.CONTRIBUTOR), Agent(2, AgentType.FRAUDSTER))
    portfolios = []
    for pay in (0, 50, 100, 200):
        updated, flows = step(state, reward_per_issue=pay, verification_quality=0, issues_per_user_month=20)
        assert flows['fraud_minting'] >= pay
        certs = updated['hypercert_portfolio']
        assert certs and len(certs) == flows['issues_created_count']
        assert len({h.work_id for h in certs}) == len(certs)
        assert all(h.implementer_id == 1 and h.created_at == 1 for h in certs)
        portfolios.append(certs)
    assert all(portfolio == portfolios[0] for portfolio in portfolios)


def test_market_budget_and_no_double_sale():
    s = economy(Agent(7, AgentType.IMPACT_BUYER, confidence=1.0))
    s['hypercert_portfolio'] = [Hypercert(0, 0, 0)]
    buying = dict(hypercert_sale_prob=10000, community_buyer_multiplier=100,
                  hypercert_no_sale_months=0)
    _, blocked = step(s, **buying, hypercert_budget=1)
    assert blocked['hc_sold_count'] == blocked['hypercert_fiat_sales'] == 0
    first, sale = step(s, **buying)
    assert sale['hc_market_sales'] == sale['hc_sold_count'] == 1
    assert sale['hc_community_sales'] == 0
    assert first['hypercert_portfolio'][0].sale_price == first['reserve_fiat'] > 0
    second, repeat = step(first, **buying)
    assert repeat['hc_sold_count'] == repeat['reserve_in_market'] == 0
    assert second['reserve_fiat'] == first['reserve_fiat']


def test_community_fiat_and_cc_are_distinct_and_locked_cc_cannot_be_spent():
    s = economy(Agent(7, AgentType.IMPACT_BUYER, 200_000, confidence=1.0), reserve=50_000)
    s['hypercert_portfolio'] = [Hypercert(0, 0, 0)]
    params = dict(community_buyer_multiplier=100)
    fiat, dollar = step(s, **params)
    assert dollar['reserve_in_community'] > 0
    assert dollar['hypercert_cc_burn'] == 0
    assert fiat['reserve_fiat'] > s['reserve_fiat']
    cc, burn = step(s, **params, hypercert_cc_fraction=1.0)
    assert cc['reserve_fiat'] == s['reserve_fiat']
    assert cc['hypercert_portfolio'][0].sale_cc == burn['hypercert_cc_burn'] > 0
    assert cc['total_burned'] == pytest.approx(2_000 + burn['hypercert_cc_burn'])
    s['redemption_queue'] = [{'agent_id': 7, 'amount': 200_000, 'timestep': 1}]
    _, blocked = step(s, **params, hypercert_cc_fraction=1.0)
    assert blocked['hc_sold_count'] == blocked['hypercert_cc_burn'] == 0


def test_zero_cap_then_reopen_preserves_claims_and_total_decay():
    s = economy(Agent(0, AgentType.PANICKER, 200_000, is_panicking=True), reserve=50_000)
    first, blocked = step(s, daily_redemption_cap=0)
    assert blocked['redemptions'] == blocked['reserve_out_redemptions'] == 0
    assert first['redemption_queue'][0]['amount'] == 198_000
    paid, reopened = step(first)
    assert reopened['new_redemptions'] == 0
    assert reopened['queue_decay'] == 1_980
    assert paid['redemption_queue'][0]['amount'] == pytest.approx(
        198_000 - reopened['queue_decay'] - reopened['redemptions'])
    expired, end = step(dict(first, demurrage_rate=1.0))
    assert end['queue_decay'] == end['demurrage_burn'] == 198_000
    assert expired['supply'] == 0
    assert expired['redemption_queue'] == []
    assert expired['reserve_fiat'] == 50_000


@pytest.mark.parametrize('bad', [
    {'daily_cap': -0.1}, {'daily_cap': 1.01}, {'reserve_floor': -0.1},
    {'days': 0}, {'days': 2.5},
])
def test_bad_clearing_limits_fail_early(bad):
    with pytest.raises(ValueError):
        settle_redemptions({1: 100}, {}, 1, 200_000, 30_000, 1_000_000, **bad)


def test_tiny_cap_cannot_pay_fiat_without_debiting_cc():
    result = settle_redemptions({1: 200_000}, {}, 1, 200_000, 30_000, 1_000_000,
                                daily_cap=1e-22)
    assert result['redemptions'] == result['reserve_out_redemptions'] == 0


def test_fail_fast_on_corrupt_ledgers_and_claims(monkeypatch):
    from kindact_sim import settlement
    from kindact_sim.policies import _concentrate
    from kindact_sim.market import trade
    from numpy.random import default_rng

    worker = Agent(1, AgentType.CONTRIBUTOR, 12)
    duplicate = economy(worker, worker)
    with pytest.raises(ValueError, match='Duplicate wallet'):
        step(duplicate)
    with pytest.raises(ArithmeticError, match='mismatch'):
        mechanisms._verify_wallets([worker], dict(total_minted=12, total_burned=0, supply=11))
    with pytest.raises(ArithmeticError, match='balance'):
        mechanisms._verify_wallets([Agent(0, AgentType.MERCHANT, -1)], {})
    with pytest.raises(ArithmeticError, match='Invalid'):
        mechanisms._stock('supply', float('nan'))
    with pytest.raises(ValueError, match='credential'):
        mechanisms.update_hypercerts({}, 1, [], economy(worker),
                                     dict(issues_created_count=1, verified_workers=[]))
    cert = Hypercert(1, 0, 0, sold=True)
    with pytest.raises(ValueError, match='sale'):
        mechanisms.update_hypercerts({}, 1, [], dict(hypercert_portfolio=[cert]),
                                     dict(sold_hypercerts={0: cert}))
    assert _concentrate([], {}, 100) == (None, 0., {})
    assert _concentrate([worker], {1: 12}, 10) == (1, 10, {})
    shop = Agent(2, AgentType.MERCHANT, acceptance_willingness=0)
    assert trade([worker, shop], {1: 12, 2: 0}, default_rng(3), .1) == []
    with pytest.raises(ValueError, match='requests'):
        settle_redemptions({1: -10}, {}, 1, 100000, 5000, 1e6)
    # Fault injection tests the safety guards against a failed quote or broken accounting.
    monkeypatch.setattr(settlement, 'compute_exchange_rate', lambda *args: 0.)
    assert settle_redemptions({1: 5}, {}, 1, 100000, 5000, 1e6)['redemptions'] == 0
    monkeypatch.setattr(settlement, 'fsum', lambda values: 1. + fsum(values))
    with pytest.raises(ArithmeticError, match='conserve'):
        settle_redemptions({1: 5}, {}, 1, 100000, 5000, 1e6)
