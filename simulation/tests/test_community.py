"""Accounting and behavioural invariants for the paired community model."""
from dataclasses import replace

import numpy as np
import pytest

from kindact_sim.community import Community, PROFILES, _willingness
from kindact_sim.comparison import ARMS, Settings


def advance(c, shock='none', useful=.5):
    return c.step(c.month + 1, np.arange(c.n, dtype=float), np.full(c.n, .6),
                  np.full(c.n, useful), shock, True)


@pytest.mark.parametrize('arm', ARMS)
@pytest.mark.parametrize('profile', PROFILES)
def test_stock_flow_and_person_level_constraints(arm, profile):
    c = Community(Settings(population=151, arm=arm, profile=profile, initial_adoption=.8))
    previous = cohort = 0
    for month in range(1, 16):
        stats, payments, hours, shops = advance(c, 'disaster' if month == 8 else 'none')
        assert stats['needs_created'] + previous == sum(
            stats[k] for k in ('avoided', 'expired', 'coalesced', 'unmet', 'resolved'))
        previous = stats['unmet']
        assert stats['follow_up'] == cohort
        cohort = stats['first_workers']
        assert stats['follow_up'] == stats['offered'] + stats['no_offer']
        assert stats['offered'] == stats['returned'] + stats['declined'] + stats['unfinished']
        assert stats['help_hours'] == sum(stats[k] for k in (
            'paid_hours', 'platform_hours', 'volunteer_hours')) == hours.sum()
        assert stats['volunteer_hours'] == stats['formal_hours'] + stats['informal_hours']
        assert stats['platform_hours'] == c.platform_labor.sum()
        assert (hours <= c.time).all()
        assert stats['help_hours'] <= stats['capacity_hours']
        assert (c.skill <= 1).all() and (c.burnout <= 1).all()
        assert stats['recipient_benefit_low_income'] <= stats['benefit']
        assert stats['platform_resolved'] <= stats['resolved']
        assert not (shops & ~c.active).any()
        if arm == 'kindact':
            assert sum(invalid for _, _, invalid in payments) == stats['fraud_paid']
            assert len(payments) - stats['fraud_paid'] == stats['platform_resolved']
        else:
            assert not payments and not shops.any()
        if arm == 'conventional':
            assert stats['platform_hours'] == stats['active'] == 0


def test_paired_shared_inputs_and_reproducibility():
    cases = [Community(Settings(arm=a, population=320)) for a in (*ARMS, 'kindact')]
    for c in cases:
        for key in ('skill', 'peers', 'time', 'income', 'base_income', 'cash_need', 'ranks'):
            np.testing.assert_array_equal(getattr(c, key), getattr(cases[0], key))
    for shock in ['none', 'recession', 'none', 'disaster'] * 3:
        steps = [advance(c, shock) for c in cases]
        assert steps[2][:2] == steps[3][:2]
        assert len({result[0]['needs_created'] for result in steps}) == 1
        for c in cases:
            for key in ('kind', 'urgency', 'busy', 'income'):
                np.testing.assert_array_equal(getattr(c, key), getattr(cases[0], key))


def test_unpaid_coordination_earns_the_same_recognition_as_zero_cc():
    s = Settings(arm='coordination', initial_adoption=1, reward=0)
    coord, kindact = Community(s), Community(replace(s, arm='kindact'))
    for _ in range(12):
        stats, _, _, _ = advance(coord)
        rows, receipts, _, _ = advance(kindact)
        assert stats == rows
        assert len(receipts) == rows['platform_resolved']
        assert all(amount == 0 and not invalid for _, amount, invalid in receipts)
        np.testing.assert_array_equal(coord.reputation, kindact.reputation)
    assert coord.reputation.max() > 0


def test_temporary_outage_suspends_without_reclassifying_members():
    c = Community(Settings(initial_adoption=1))
    advance(c)
    assert np.array_equal(c.founders, c.active)
    for _ in range(2):
        stats, payments, _, _ = advance(c, 'outage')
        assert not payments and stats['active'] == stats['departures'] == 0
        assert c.suspended.all()
    stats = advance(c)[0]
    assert stats['active'] > 0 and stats['returns'] == 0
    stats, payments, _, _ = advance(c, 'withdrawal')
    assert stats['active'] == stats['platform_resolved'] == 0
    assert not payments and not c.suspended.any()
    assert stats['volunteer_hours'] > 0


def test_thwarted_fraud_does_not_issue_or_increase_service():
    s = Settings(initial_adoption=1, strategic_share=1, verification=0)
    a, b = Community(s), Community(replace(s, verification=1))
    exposed, paid, *_ = advance(a)
    protected, safe, *_ = advance(b)
    assert exposed['fraud_attempts'] == exposed['fraud_paid'] > 0
    assert protected['fraud_paid'] == 0
    assert exposed['benefit'] == protected['benefit']
    assert [claim for claim in paid if not claim[-1]] == safe


def test_conditions_change_membership_and_discretionary_time():
    base = Settings(population=500, initial_adoption=1)
    control, costly, shock = [Community(config) for config in
                              (base, replace(base, access_fee=500), base)]
    normal = advance(control)[0]
    assert advance(costly)[0]['active'] < normal['active']
    crisis = advance(shock, 'disaster')[0]
    assert crisis['capacity_hours'] < normal['capacity_hours']
    assert crisis['needs_created'] > normal['needs_created']
    assert advance(control, 'recession')[0]['active'] > 0
    assert np.all(control.income < control.base_income)


def test_closed_platform_and_impossible_fit():
    c = Community(Settings(task_fit=0, strategic_share=0))
    stats, receipts, *_ = advance(c)
    assert not receipts
    assert stats['platform_hours'] == stats['platform_resolved'] == 0
    assert stats['volunteer_hours'] > 0 and stats['paid_hours'] > 0
    with pytest.raises(ValueError):
        c.step(3, None, None, None, 'none', True)


def test_behavioural_theories_have_distinct_predictions():
    def probability(theory, value, pay, social):
        v = np.ones(1)
        return _willingness(theory, v * .2, v * .6, v * value, v * pay,
                            v * social, v * .5)[0]
    assert probability('economic', 10, 20, .5) > probability('economic', 0, 0, .5)
    assert probability('intrinsic', 10, 20, .5) == probability('intrinsic', 0, 0, .5)
    assert probability('crowding', .1, 1, .5) < probability('crowding', 0, 0, .5)
    assert probability('reciprocity', 0, 0, .8) > probability('reciprocity', 0, 0, .1)


@pytest.mark.parametrize('rule', ['flat', 'effort', 'impact', 'scarcity'])
def test_reward_basis_and_capture(rule):
    c = Community(Settings(reward_rule=rule, strategic_share=1))
    c.kind[:4] = np.arange(4)
    c.urgency[:4] = 1.
    tasks = np.arange(4)
    def quotes():
        return c._reward(tasks, tasks, np.arange(c.n, dtype=float))
    equal = quotes()
    assert (equal > 0).all()
    assert (equal[0] == equal[3]) == (rule == 'flat')
    c.s = replace(c.s, governance='captured')
    assert (quotes() > equal).all()


def test_short_informal_help_uses_capacity_and_never_issues_receipts():
    c = Community(Settings(initial_adoption=0, short_help_rate=1., strategic_share=0))
    c.informal[:] = True
    c.time[::2] = .25
    stats, receipts, labour, _ = advance(c)
    assert not receipts
    assert stats['short_help'] > 0 and stats['short_help_blocked'] > 0
    assert stats['short_help'] / 2 == stats['short_help_hours'] <= stats['informal_hours']
    assert np.all(labour <= c.time)
    assert not c.informal_this_month[::2].any()
    assert stats['needs_created'] == stats['resolved'] + stats['expired'] + stats['unmet']
