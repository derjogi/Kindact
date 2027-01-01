"""Accounting screen on realised cash flows, holding demand and payout behaviour fixed."""
import numpy as np
import pandas as pd


def monthly_contract(costs, runway):
    """Flat monthly payment covering all bills and restoring the opening cash.

    The partner pays before bills fall due. Ignore all other income. A large
    early bill can raise the minimum above the mean cost over the whole run.
    """
    costs = np.asarray(costs, dtype=float)
    if (costs.ndim != 1 or not costs.size or not np.isfinite(costs).all() or
            (costs < 0).any() or not np.isfinite(runway) or runway < 0):
        raise ValueError('Provide nonnegative finite monthly costs and opening cash')
    due = (costs.cumsum() - runway) / np.arange(1, len(costs)+1)
    return max(costs.mean(), due.max())


def funding_window(monthly, settings):
    """Bounds on one constant fraction of retained certificate receipts going to reserve.

    No grants, transfers or new CC buyers. Preserve opening cash by the end, pay the observed
    withdrawals, and remain above the backing floor at each close. The lower bound
    protects reserve, the upper bound pays operations. This is a necessary screen
    for the *given path*, not a forecast of reactions to changing the split.
    """
    output = []
    for draw, group in monthly[monthly.arm == 'kindact'].groupby('draw'):
        path = group.sort_values('month')
        sales = path.sales_usd.cumsum().to_numpy()
        costs = (path.operating_cost - path.fees_usd).cumsum().to_numpy()
        paid = path.cash_paid.cumsum().to_numpy()
        floor = settings.reserve_floor if settings.redemption != 'never' else 0.
        opening = 0. if settings.launch == 'empty' else settings.initial_reserve
        reserve_need = paid + floor * path.supply.to_numpy() - opening
        ops_need = costs - settings.initial_runway
        # Both opening balances must be replenished at the end of the horizon.
        reserve_need[-1] = max(reserve_need[-1], paid[-1])
        ops_need[-1] = max(ops_need[-1], costs[-1])
        # Payouts precede this month's sales. The floor is tested at close.
        prior_sales = np.r_[0., sales[:-1]]
        prior_positive = prior_sales > 0
        positive = sales > 0
        early_gap = ((~positive) & ((reserve_need > 1e-8) | (ops_need > 1e-8))).any()
        early_gap |= ((~prior_positive) & (paid > opening + 1e-8)).any()
        lower = max(0., np.max(reserve_need[positive] / sales[positive], initial=0.),
                    np.max((paid[prior_positive] - opening) / prior_sales[prior_positive], initial=0.))
        upper = 1 - max(0., np.max(ops_need[positive] / sales[positive], initial=0.))
        possible = not early_gap and lower <= upper + 1e-10
        output.append(dict(
            draw=draw, feasible=possible, gap_before_sales=bool(early_gap),
            min_reserve_share=lower if possible else np.nan,
            max_reserve_share=upper if possible else np.nan,
            current_split_fits=possible and lower-1e-10 <= settings.reserve_share <= upper+1e-10,
            gross_sales_usd=path.get('gross_sales_usd', path.sales_usd).sum(),
            retained_sales_usd=sales[-1], withdrawals_usd=paid[-1],
            operating_net_cost_usd=costs[-1],
            extra_sales_lower_bound_usd=max(0., max(0., costs[-1]) + paid[-1] - sales[-1]),
        ))
    return pd.DataFrame(output)
