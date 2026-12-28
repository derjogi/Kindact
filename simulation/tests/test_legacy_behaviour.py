"""Regression checks for interpersonal cash feedback and participation accounting."""
import pytest

from kindact_sim.agent_config import AgentConfig
from kindact_sim.behaviour import retention
from kindact_sim.confidence import cash_feedback
from kindact_sim.mechanisms import update_agents
from kindact_sim.results import load_result, save_result, snapshot
from kindact_sim.run import run_simulation
from kindact_sim.scenarios import CASH_DEFAULTS, SCENARIOS
from kindact_sim.state import build_genesis_state, exchange_open
from kindact_sim.types import Agent, AgentType


def test_unpaid_verified_work_counts_and_fraud_does_not():
    def activity(pay, worked, policy=2):
        state = build_genesis_state(0)
        state.update(agents=[Agent(0, AgentType.CONTRIBUTOR, activity_level=.5)],
                     timestep=1, _policy_signals=dict(work_done={0} if worked else set(),
                                                      earnings={0: pay}))
        params = dict(SCENARIOS['bootstrap'].params, cashout_policy=policy)
        return update_agents(params, 2, [], state, {})[1][0].activity_level

    assert activity(50, True) == activity(0, True) > activity(50, False)
    assert activity(50, False) == activity(0, False)
    assert activity(0, True, 0) < activity(50, True, 0)


def test_failed_payout_feedback_is_personal_and_conditional():
    a = Agent(1, AgentType.CONTRIBUTOR, cash_preference=1.)
    def reaction(policy, direct=True, spent=False, hearsay=.15, success=0.):
        params = dict(CASH_DEFAULTS, cashout_policy=policy, cashout_hearsay=hearsay)
        return cash_feedback(a, params, .1, success, claimant=direct, spent=spent)[1]

    assert reaction(1) is None
    assert reaction(3) < reaction(2) < .5
    assert reaction(3) < reaction(3, spent=True) < reaction(3, direct=False) < .5
    assert reaction(3, direct=False, hearsay=0) == .5
    assert reaction(3, success=1) == .5
    a.cash_preference = 0.
    assert reaction(3) == .5


def test_no_market_means_no_queue_no_run_and_no_speculative_purchase():
    df = run_simulation('bank_run', timesteps=21, param_overrides=dict(cashout_policy=1))
    assert not df.exchange_open.any() and not df.queued_cc.any()
    for entry in df.iloc[-1].events_log:
        assert entry['desired_redemptions'] == 0
        assert entry['reserve_in_purchases'] == 0
        assert entry['confidence_shock'] == 0


def test_promised_cash_claims_survive_paused_settlement():
    def first(policy):
        return run_simulation('funded_reference', timesteps=1, agent_config=AgentConfig(
            population_mix={'contributor': 1.}), param_overrides=dict(
            cashout_policy=policy, daily_redemption_cap=0, growth_rate=0)).iloc[0]

    promised, conditional = first(3), first(2)
    assert promised.queued_cc > conditional.queued_cc == 0
    assert promised.avg_confidence < conditional.avg_confidence
    assert promised.events_log[0]['redemptions'] == 0


def test_followup_reasons_are_mutually_exclusive():
    people = [Agent(i, AgentType.CONTRIBUTOR, first_work_month=1) for i in range(8)]
    signals = dict(leaving={0}, panicking={0, 1}, whale_id=2, raw_recipients={3, 6, 7},
                   eligible_workers={3, 4, 6, 7})
    counts = retention(people, 2, {6, 7}, {6}, signals=signals)
    assert counts['declined'] == counts['returned'] == 1
    assert counts['no_offer'] == 6
    for reason in ('left', 'panic', 'whale', 'unsuitable', 'no_task', 'inactive'):
        assert counts['missed_' + reason] == 1


@pytest.mark.parametrize('bad', [dict(cashout_policy=4), dict(cashout_policy=1.5),
                                 dict(cashout_hearsay=1.1), dict(cashout_reliance=-.1)])
def test_invalid_cash_settings(bad):
    with pytest.raises(ValueError):
        run_simulation('bootstrap', timesteps=1, param_overrides=bad)


def test_first_behavioural_snapshots_restore_earlier_rules(tmp_path):
    settings = {k: v for k, v in SCENARIOS['funded_reference'].params.items() if k not in CASH_DEFAULTS}
    params = dict(scenario_name='funded_reference', n_runs=1, timesteps=3, seed=42, param_overrides=settings)
    df = run_simulation('funded_reference', timesteps=3, compact=True, param_overrides=dict(cashout_policy=0))
    path = save_result(tmp_path, 'before', snapshot(df, params, AgentConfig()))
    restored = load_result(path)
    assert restored['params']['param_overrides']['cashout_policy'] == 0
    replay = run_simulation(compact=True, **restored['params'])
    assert df.events_log.iloc[-1] == replay.events_log.iloc[-1]


def test_gate_is_inclusive_but_zero_supply_never_opens():
    assert not exchange_open(0., 1., gate=0.)
    assert exchange_open(10., 1., gate=10.)
    assert not exchange_open(10., 1., gate=11.)
