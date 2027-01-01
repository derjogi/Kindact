import pandas as pd
import pytest

from kindact_sim.comparison import Settings
from kindact_sim.feasibility import funding_window, monthly_contract


def test_contract_covers_early_bills_and_replenishes_opening_cash():
    assert monthly_contract([500, 100, 0], 100) == 400
    assert monthly_contract([500, 100, 0], 300) == 200
    assert monthly_contract([20, 880, 0], 100) == 400
    for costs, runway in [([], 0), ([-1], 0), ([1], -10), ([float('nan')], 1)]:
        with pytest.raises(ValueError):
            monthly_contract(costs, runway)


def screen(sales, costs, payouts, **kwargs):
    rows = pd.DataFrame(dict(draw=1, arm='kindact', month=range(1, len(sales)+1),
                             supply=0., fees_usd=0., operating_cost=costs,
                             cash_paid=payouts, sales_usd=sales))
    return funding_window(rows, Settings(**kwargs)).iloc[0]


def test_funding_interval_and_shortfall():
    row = screen([100], [40], [45])
    assert row.current_split_fits and row.min_reserve_share == .45 and row.max_reserve_share == .6
    row = screen([100], [60], [45])
    assert not row.feasible and row.extra_sales_lower_bound_usd == 5
    assert pd.isna(row.min_reserve_share)
    row = screen([100], [80], [10])
    assert row.feasible and not row.current_split_fits
    assert row.max_reserve_share == pytest.approx(.2)


def test_timing_and_empty_market():
    row = screen([0, 1000], [20, 20], [0, 0], initial_runway=0, monthly_grant=50)
    assert row.gap_before_sales and not row.feasible and row.extra_sales_lower_bound_usd == 0
    assert not screen([100], [0], [10], initial_reserve=0).feasible
    assert screen([0], [0], [0]).feasible
    assert not screen([0], [1], [0]).feasible


def test_binding_floor_even_when_operating_income_covers_costs():
    df = pd.DataFrame([dict(draw=1, arm='kindact', month=1, supply=1000., fees_usd=100.,
                            operating_cost=50., cash_paid=0., sales_usd=40.)])
    assert not funding_window(df, Settings(initial_reserve=0.)).iloc[0].feasible
    assert funding_window(df, Settings(initial_reserve=0., redemption='never')).iloc[0].feasible
