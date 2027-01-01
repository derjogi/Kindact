"""Reproduce the two access studies and check the money and certificate ledgers."""
from dataclasses import replace

import numpy as np
import pytest

from kindact_sim.comparison import Settings, compare, summarize
from kindact_sim.feasibility import funding_window
from kindact_sim.hypercerts import BuyerMarket
from kindact_sim.settlement import settle_redemptions
from kindact_sim.study import design
from scripts.study_access import policies
from scripts.study_launch import evaluate, points, variants


@pytest.mark.parametrize('bad', [
    {'renewal_rate': 1.1}, {'provider_share': -.1}, {'renewal_budget': 'unlimited'},
    {'renewal_mode': 'maybe'}, {'rights_start_month': 0}, {'sales_start_month': 1.5},
    {'replenish_reserve': 1}, {'fee_deterrence': -1.},
])
def test_invalid_settings(bad):
    with pytest.raises(ValueError):
        Settings(**bad)


@pytest.mark.parametrize('budget,expected', [('shared', 2), ('additional', 4)])
def test_each_renewal_uses_another_certificate(budget, expected):
    s = Settings(renewal_rate=1., sale_probability=1., renewal_budget=budget, external_budget=100.,
                 price=50., provider_share=.25, sales_start_month=2, rights_start_month=3)
    m = BuyerMarket(s)
    assert m.sell(1, 10, True).sold == 0
    assert m.sell(2, 10, True).sold == m.sell(3, 10, True).sold == 2
    assert m.sell(14, 10, True).due == 0
    sale = m.sell(15, 10, True)
    assert sale.due == sale.repeat == 2
    assert sale.sold == expected
    assert sale.net == sale.gross * .75 == expected * 37.5
    limited = m.sell(27, 1, True)
    assert limited.due == expected and limited.sold == limited.repeat == 1
    blocked = m.sell(39, 10, False)
    assert blocked.due == 1 and blocked.sold == 0
    assert m.sell(51, 10, True).due == 0


def test_loyal_customers_are_sampled_once():
    base = Settings(renewal_rate=.5, sale_probability=1., external_budget=5000.)
    annual = BuyerMarket(base)
    loyal = BuyerMarket(replace(base, renewal_mode='loyal'))
    for market in (annual, loyal):
        assert market.sell(1, 100, True).sold == 100
    cohort = annual.sell(13, 100, True).repeat
    assert 0 < cohort < 100 and loyal.sell(13, cohort, True).repeat == cohort
    assert loyal.sell(25, 100, True).repeat == cohort
    # Give the annual market only renewal stock too, with no first purchases.
    annual = BuyerMarket(base)
    annual.sell(1, 100, True)
    annual.sell(13, cohort, True)
    assert annual.sell(25, 100, True).repeat < cohort


def test_transfer_after_payout_protects_runway_and_preserves_net_sales():
    s = Settings(months=14, initial_adoption=1., initial_supply=50_000., initial_reserve=10_000.,
                 gate=0., review_cost=0., infrastructure_cost=0., operating_cost=0.,
                 access_fee=5., replenish_reserve=True, renewal_rate=1., sale_probability=1.,
                 provider_share=.25)
    frame = compare(s)
    k = frame[frame.arm == 'kindact'].reset_index(drop=True)
    assert k.cash_paid[0] > 0
    assert k.reserve_transfer_usd[0] == pytest.approx(k.cash_paid[0], abs=1e-8)
    assert k.renewals.sum() == k.sold[1] > 0 and k.renewals.iloc[:-1].sum() == 0
    assert k.sold[0] == 0 and (k.sold == k.first_sales + k.renewals).all()
    assert (k.inventory == (k.issued - k.sold).cumsum()).all()
    assert (k.operating_balance >= s.initial_runway).all()
    assert (k.loc[k.reserve_transfer_usd > 0, 'reserve'] <= s.initial_reserve).all()
    np.testing.assert_allclose(k.sales_usd, k.gross_sales_usd - k.provider_usd)
    np.testing.assert_allclose(k.reserve, s.initial_reserve + (
        k.sales_usd * s.reserve_share + k.reserve_transfer_usd - k.cash_paid).cumsum())
    np.testing.assert_allclose(k.reserve + k.operating_balance, s.initial_reserve + s.initial_runway +
                               (k.sales_usd + k.fees_usd - k.cash_paid - k.operating_cost).cumsum())
    assert summarize(frame).iloc[-1].reserve_change == pytest.approx(k.reserve.iloc[-1] - s.initial_reserve)
    window = funding_window(frame, s).iloc[0]
    assert window.retained_sales_usd == k.sales_usd.sum() < window.gross_sales_usd
    assert frame[frame.arm != 'kindact'].reserve_transfer_usd.sum() == 0


def test_grants_cannot_be_transferred():
    s = Settings(months=4, access_fee=0., fee_rate=0., external_budget=0., monthly_grant=1000.,
                 replenish_reserve=True)
    k = compare(s).query("arm == 'kindact'")
    assert k.cash_paid.sum() > 0 and k.operating_balance.min() > s.initial_runway
    assert k.reserve_transfer_usd.sum() == 0


def test_available_days_are_distinct_from_payment_days():
    for claims, paid_days in [({}, 0), ({1: 1.}, 1)]:
        result = settle_redemptions(claims, {}, 1, 200_000., 50_000., 1_000_000.)
        assert result['open_days'] == 30 and result['redemption_days'] == paid_days
    capped = settle_redemptions({}, {}, 1, 200_000., 50_000., 1_000_000., daily_cap=0.)
    assert capped['open_days'] == 0
    assert compare(Settings(months=1, redemption='never')).open_days.sum() == 0
    # Just one payment closes the exchange for the remaining 29 days.
    result = settle_redemptions({1: 20.}, {}, 1, 100_010., 20_000., 1_000_000.)
    assert result['open_days'] == result['redemption_days'] == 1
    assert not result['redemption_queue']


def test_opening_months_can_hide_long_closures():
    s = Settings(seed=5001, months=240, formal_scale=1.2, informal_scale=1.1)
    candidate = dict(policies(s))['candidate']
    row = summarize(compare(candidate)).iloc[-1]
    assert row.open_months == 185 and row.open_days == 2051
    assert row.daily_availability_ratio == pytest.approx(2051 / 7200)
    assert row.availability_ratio == pytest.approx(185 / 240)


def test_returning_buyers_in_the_worked_example():
    point = list(design(Settings(seed=10000, months=240, shock_month=19), 105))[46]
    cases = dict(policies(point))
    for name, sold, passed in [('old sales model', 1615, False), ('75 loyal shared budget', 1618, False),
                               ('75 loyal group', 3287, True)]:
        row = summarize(compare(cases[name])).iloc[-1]
        assert row.sold == sold and row.sustainable == passed


def test_comparing_launch_costs_only_changes_matching_costs():
    cases = dict(variants('launch', next(points('launch'))))
    regular, equal = [evaluate(('launch', key, cases[key]))
                      for key in ('PRD cash proxy', 'equal coordination cost')]
    assert regular['fees_usd'] == regular['cash_paid'] == regular['sales_usd'] == 0
    assert regular['kindact_contract'] == equal['kindact_contract']
    assert equal['coordination_first_90_days'] == 2 * regular['coordination_first_90_days']
    assert regular['vs_coordination_benefit'] == equal['vs_coordination_benefit']


def test_fee_deterrence_is_separate_from_charging_the_fee():
    cases = dict(variants('fees', next(points('fees'))))
    free, paid = [evaluate(('fees', key, cases[key])) for key in ('fee-free', 'no deterrence')]
    assert paid['fees_usd'] > free['fees_usd']
    assert paid['active'] == free['active']
