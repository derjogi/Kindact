import pandas as pd
import pytest

from kindact_sim.behaviour import probability, retention
from kindact_sim.run import run_simulation
from kindact_sim.types import Agent, AgentType


def test_people_not_tasks():
    cohort = [Agent(i, AgentType.CONTRIBUTOR, first_work_month=1) for i in range(20)]
    cohort.append(Agent(20, AgentType.PANICKER, first_work_month=2))
    assert retention(cohort, 2, set(range(12)), set(range(8))) == dict(
        first_workers=1, follow_up=20, no_offer=8, offered=12, returned=8, declined=4)


def test_reward_needs_an_outlet():
    a = Agent(1, AgentType.CONTRIBUTOR, intrinsic_motivation=.2, confidence=.8)
    assert probability(a, 100, 0, 50) == probability(a, 0, 1, 50) == .2
    assert .2 < probability(a, 50, .5, 50) < probability(a, 100, .5, 50) < 1


def test_followup_with_no_pay_and_compact_history():
    args = dict(scenario_name='bootstrap', n_runs=2, timesteps=10,
                param_overrides=dict(reward_per_issue=0, merchant_access=0, daily_redemption_cap=0))
    df = run_simulation(**args)
    assert df.first_workers.sum() > 0
    for _, rows in df.groupby("run"):
        first, second = rows.iloc[:2]._policy_signals
        assert rows.iloc[0].first_workers == len(first["work_done"]) > 0
        assert rows.iloc[1].returned == len(first["work_done"] & second["work_done"])
        assert rows.iloc[1].offered == len(first["work_done"] & second["work_offered"])
    assert (df.follow_up == df.groupby('run').first_workers.shift(fill_value=0)).all()
    assert (df.follow_up == df.no_offer + df.declined + df.returned).all()
    assert (df.offered == df.declined + df.returned).all()
    assert (df.completed_tasks <= df.feasible_offers).all()
    assert (df.feasible_offers <= df.raw_offers).all()
    assert all(e['trade_count'] == 0 and e['redemptions'] == 0 for e in df.iloc[-1].events_log)
    compact = run_simulation(**args, compact=True)
    for k in ('returned', 'offered', 'first_workers', 'declined', 'no_offer', 'completed_tasks'):
        pd.testing.assert_series_equal(df[k], compact[k])


def test_infeasible_work_cannot_mint():
    df = run_simulation('bootstrap', timesteps=4, param_overrides=dict(task_fit=0))
    assert df.raw_offers.sum() and not df.completed_tasks.sum() and not df.follow_up.sum()


def test_matched_opening_offers_and_outlets():
    def first(pay, merchants, cap):
        return run_simulation('funded_reference', n_runs=10, timesteps=1, param_overrides=dict(
            reward_per_issue=pay, merchant_access=merchants, daily_redemption_cap=cap))
    closed = first(1000, 0, 0)
    for merchants, cap in [(1, 0), (0, .1)]:
        open_market = first(1000, merchants, cap)
        assert open_market.feasible_offers.equals(closed.feasible_offers)
        assert open_market.completed_tasks.sum() > closed.completed_tasks.sum()
    assert first(0, 1, .1).completed_tasks.sum() > closed.completed_tasks.sum()
    assert 'follow_up' not in run_simulation('bootstrap', timesteps=2, param_overrides=dict(behavioural_work=0))


@pytest.mark.parametrize('bad', [dict(task_fit=1.1), dict(worker_cashout=-1),
                                 dict(behavioural_work=.5), dict(reward_reference=0)])
def test_bad_parameters(bad):
    with pytest.raises(ValueError):
        run_simulation('bootstrap', timesteps=1, param_overrides=bad)


def test_spectrum_and_personal_thresholds():
    a = Agent(1, AgentType.CONTRIBUTOR, intrinsic_motivation=.6, confidence=.8)
    def chance(reward):
        return probability(a, reward, 1., 50., crowd_share=.25, neutral_share=.25, crowd_strength=.25)

    a.response_rank = .1
    assert chance(1) < chance(0) < chance(1000)
    a.response_rank = .4
    assert chance(0) == chance(1) == chance(1000)
    a.response_rank = .9
    assert chance(0) < chance(1) < chance(1000)
    baseline = chance(50)
    a.reward_scale = 2.
    assert chance(50) < baseline
    with pytest.raises(ValueError):
        run_simulation('bootstrap', param_overrides=dict(crowd_share=.9, neutral_share=.2))


def test_support_affects_future_decisions_only():
    def simulate(support):
        return run_simulation('bootstrap', timesteps=2, n_runs=10, param_overrides=dict(
            volunteer_support=support, issues_per_user_month=3.))
    low, high = simulate(0), simulate(1)
    assert low.iloc[::2].completed_tasks.equals(high.iloc[::2].completed_tasks)
    assert low.feasible_offers.equals(high.feasible_offers)
    assert low.returned.sum() < high.returned.sum()


def test_old_snapshots_restore_legacy_controls(tmp_path):
    from kindact_sim.agent_config import AgentConfig
    from kindact_sim.results import snapshot, save_result, load_result
    from kindact_sim.scenarios import SCENARIOS, WORK_DEFAULTS

    settings = {k: v for k, v in SCENARIOS['bootstrap'].params.items() if k not in WORK_DEFAULTS}
    params = dict(scenario_name='bootstrap', n_runs=1, timesteps=2, seed=42, param_overrides=settings)
    df = run_simulation('bootstrap', timesteps=2, compact=True, param_overrides=dict(behavioural_work=0))
    path = save_result(tmp_path, 'old', snapshot(df, params, AgentConfig()))
    restored = load_result(path)
    assert restored['params']['param_overrides']['behavioural_work'] == 0
    assert 'follow_up' not in restored['df']
