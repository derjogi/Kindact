"""Financial and causal invariants across community arms."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from kindact_sim.comparison import Settings, compare, summarize, sensitivity, _distribution


def test_paired_randomness_and_determinism():
    s = Settings(population=55, months=5)
    df = compare(s, 2)
    pd.testing.assert_frame_equal(compare(s, 2), df)
    assert df.groupby(['draw', 'month']).needs_created.nunique().max() == 1
    assert (df.query('arm != "kindact"').supply == 0).all()
    assert df.groupby('draw').seed.first().tolist() == [42, 43]
    changed = compare(replace(s, daily_cap=0., redemption='promised', reward=120.), 2)
    pd.testing.assert_frame_equal(df[df.arm != 'kindact'], changed[changed.arm != 'kindact'])
    summary = summarize(df)
    for _, arms in summary.groupby('draw'):
        assert arms.delta_benefit.iloc[0] == 0
        assert arms.vs_coordination_benefit.iloc[-1] == pytest.approx(
            arms.benefit.iloc[-1] - arms.benefit.iloc[1])


@pytest.mark.parametrize('redemption', ['never', 'limited', 'open', 'promised'])
def test_all_ledgers_and_locked_balances(redemption):
    s = Settings(months=12, population=125, gate=0, redemption=redemption, daily_cap=.0001,
                 buy_budget=120., monthly_grant=50., initial_adoption=.8,
                 strategic_share=.5, verification=.1, merchant_share=.6)
    d = compare(s).query('arm == "kindact"')
    np.testing.assert_allclose(d.supply, s.initial_supply + (
        d.earned_cc + d.purchase_cc - d.redeemed_cc - d.demurrage_cc).cumsum())
    np.testing.assert_allclose(d.queue, (d.withdrawals - d.queue_decay - d.redeemed_cc).cumsum(), atol=1e-8)
    np.testing.assert_allclose(d.reserve, s.initial_reserve + (
        d.sales_usd * s.reserve_share + d.purchases_usd - d.cash_paid).cumsum())
    np.testing.assert_allclose(d.operating_balance - d.arrears,
                               s.initial_runway + (d.operating_revenue + d.grants - d.operating_cost).cumsum())
    assert d.inventory.tolist() == (d.issued - d.sold).cumsum().tolist()
    assert (d.issued == d.platform_resolved).all()
    assert d.fraudulent_cc.sum() > 0
    assert d.trade_cc.sum() > 0 and d.sold.iloc[0] == 0
    if redemption == 'never':
        assert d.withdrawals.sum() == d.cash_paid.sum() == 0
    if redemption == 'promised':
        assert d.queue.sum() > 0 and d.queue_decay.sum() > 0


def test_empty_start_and_unpaid_verified_work():
    s = Settings(months=6, reward=0, gate=0., launch='empty', redemption='open', initial_adoption=1.)
    d = compare(s).query('arm == "kindact"')
    assert d.supply.sum() == d.earned_cc.sum() == d.cash_paid.sum() == 0.
    assert d.issued.sum() == d.platform_resolved.sum() > 0
    assert d.reserve.iloc[0] == 0 and d.open_months.sum() == 0


def test_changed_member_launch_and_promise():
    s = Settings(months=2, launch='members', demurrage=0., daily_cap=0.,
                 initial_adoption=.5, redemption='promised', reward=0.)
    d = compare(s).query('arm == "kindact"')
    assert d.early_balance.iloc[0] == pytest.approx(s.initial_supply)
    assert d.supply.iloc[0] == pytest.approx(s.initial_supply)
    assert d.queue.sum() > 0 and d.trust.iloc[0] < .6
    conditional = compare(replace(s, redemption='limited')).query('arm == "kindact"')
    assert conditional.queue.sum() == 0 and conditional.trust.iloc[0] == pytest.approx(.6)


def test_separate_runway_from_reserve_and_revenue():
    s = Settings(months=4, operating_cost=100., review_cost=0., infrastructure_cost=0.,
                 initial_runway=120., external_budget=0., buy_budget=0., fee_rate=0.)
    poor = summarize(compare(s)).iloc[-1]
    assert poor.reserve > 0 and poor.arrears == poor.unfunded_cost == 280.
    assert not poor.solvent and poor.first_shortfall == 2
    rich = summarize(compare(replace(s, monthly_grant=100.))).iloc[-1]
    assert rich.solvent and not rich.sustainable and rich.coverage == 0.
    assert rich.external_dependency == 1.


def test_shocks_outage_and_permanent_withdrawal():
    s = Settings(months=7, shock_month=3, shock_duration=2, shock='funding_loss',
                 monthly_grant=50., buy_budget=200.)
    d = compare(s).query('arm == "kindact"')
    assert (d.external_cash.to_numpy() > 0).tolist() == [True, True, False, False, True, True, True]
    outage = compare(replace(s, shock='outage')).query('arm == "kindact"')
    assert outage.active.iloc[2:4].sum() == 0 and outage.active.iloc[4] > 0
    stop = compare(replace(s, shock='withdrawal')).query('arm == "kindact"')
    assert stop.iloc[2:].active.sum() == stop.iloc[2:].operating_cost.sum() == 0
    assert stop.iloc[2:].resolved.sum() > 0 and stop.iloc[1:].supply.nunique() == 1


def test_distributions_and_screening():
    assert _distribution(np.zeros(50)) == (0, 0, 0)
    assert _distribution(np.ones(100)) == pytest.approx((0, .1, .01))
    assert _distribution(np.eye(1, 100)[0]) == pytest.approx((.99, 1, 1))
    result = sensitivity(Settings(months=1, population=12))
    assert len(result) == 3 * result.variant.nunique()
    assert set(result.arm) == {'conventional', 'coordination', 'kindact'}
    assert result.query('variant == "no external cash"').external_cash.sum() == 0


@pytest.mark.parametrize('bad', [
    dict(population=1), dict(months=False), dict(seed=-1), dict(reserve_floor=1.1),
    dict(daily_cap=-.1), dict(redemption='invalid'), dict(reward=float('nan')),
    dict(operating_cost=float('inf')), dict(verification=True), dict(profile='unknown'),
])
def test_bad_inputs(bad):
    with pytest.raises(ValueError):
        Settings(**bad)


def test_occasional_gate_access_does_not_pass_service_screen():
    s = Settings(population=20, months=4, operating_cost=0., review_cost=0.,
                 infrastructure_cost=0., cash_demand=0., demurrage=.1,
                 reward=0., initial_supply=120000., gate=100000.)
    result = summarize(compare(s)).iloc[-1]
    assert result.open_months == 1
    assert result.solvent and result.service_ratio == 1.
    assert result.availability_ratio == .25 and not result.sustainable
