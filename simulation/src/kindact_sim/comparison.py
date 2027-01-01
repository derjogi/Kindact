"""Simulate paired communities. Only the Kindact arm issues CC and holds a reserve."""
from dataclasses import dataclass, fields, replace
from math import isfinite
from numbers import Real

import numpy as np
import pandas as pd

from kindact_sim.community import Community, PROFILES
from kindact_sim.hypercerts import BuyerMarket, Sales
from kindact_sim.settlement import settle_redemptions
from kindact_sim.state import compute_exchange_rate

ARMS = ('conventional', 'coordination', 'kindact')
THEORIES = ('mixed', 'economic', 'intrinsic', 'crowding', 'reciprocity')
SHOCKS = ('none', 'recession', 'disaster', 'funding_loss', 'outage', 'withdrawal')


@dataclass(frozen=True)
class Settings:
    population: int = 250
    months: int = 36
    seed: int = 42
    arm: str = 'kindact'
    profile: str = 'suburban'
    theory: str = 'mixed'
    reward: float = 50.
    reward_rule: str = 'flat'
    verification: float = .9
    strategic_share: float = .05
    support: float = .5
    recognition: float = .5
    initial_adoption: float = .25
    merchant_share: float = .15
    governance: str = 'equal'
    network: str = 'local'
    task_fit: float = .8
    shock: str = 'none'
    shock_month: int = 13
    shock_duration: int = 3
    demurrage: float = .01
    redemption: str = 'limited'
    reserve_floor: float = .05
    daily_cap: float = .01
    gate: float = 100_000.
    initial_reserve: float = 50_000.
    initial_supply: float = 250_000.
    external_budget: float = 1_000.
    sale_probability: float = .1
    price: float = 50.
    operating_cost: float = 250.
    fee_rate: float = .01
    access_fee: float = 0.
    buy_budget: float = 0.
    initial_runway: float = 5_000.
    monthly_grant: float = 0.
    reserve_share: float = .5
    reserve_target: float = 1_000_000.
    infrastructure_cost: float = .5  # per active member per month
    review_cost: float = .5  # per submission at full verification
    coordination_cost_share: float = .5
    cash_demand: float = .10
    reach: float = .15  # weight assigned to peers' cash experiences
    launch: str = 'equal'
    formal_scale: float = 1.
    informal_scale: float = 1.
    short_help_rate: float = .6
    fee_deterrence: float = 1.
    replenish_reserve: bool = False
    renewal_rate: float = 0.
    renewal_mode: str = 'annual'
    renewal_budget: str = 'shared'
    rights_start_month: int = 1
    sales_start_month: int = 1
    provider_share: float = 0.

    def __post_init__(self):
        options = dict(arm=ARMS, profile=PROFILES, theory=THEORIES, shock=SHOCKS,
                       reward_rule=('flat', 'effort', 'scarcity', 'impact'),
                       governance=('equal', 'weighted', 'captured'), network=('local', 'global'),
                       redemption=('never', 'promised', 'limited', 'open'),
                       launch=('equal', 'members', 'empty'),
                       renewal_mode=('annual', 'loyal'), renewal_budget=('shared', 'additional'))
        fractions = {'short_help_rate', 'verification', 'strategic_share', 'support', 'recognition',
                     'initial_adoption', 'merchant_share', 'task_fit', 'demurrage',
                     'reserve_floor', 'daily_cap', 'sale_probability', 'fee_rate',
                     'reserve_share', 'coordination_cost_share', 'cash_demand', 'reach',
                     'renewal_rate', 'provider_share'}
        for f in fields(self):
            k, v = f.name, getattr(self, f.name)
            if k in options:
                if v not in options[k]:
                    raise ValueError(f'Unsupported {k}: {v}')
            elif f.type is bool:
                if type(v) is not bool:
                    raise ValueError(f'Invalid boolean {k}')
            elif f.type is int:
                if type(v) is not int or v < (0 if k == 'seed' else 1):
                    raise ValueError(f'Invalid integer {k}')
            elif (isinstance(v, bool) or not isinstance(v, Real) or not isfinite(v)
                  or v < 0 or (k in fractions and v > 1)):
                raise ValueError(f'Invalid {k}')
        if self.population < 10 or self.reserve_target <= 0:
            raise ValueError('Use at least 10 residents and a positive reserve target')


def _distribution(values):
    """Gini and top shares of nonnegative balances, including nonholders."""
    v = np.sort(values)
    n, total = len(v), v.sum()
    if not total:
        return 0., 0., 0.
    relative = v / total
    gini = 2 * np.arange(1, n + 1).dot(relative) / n - (n + 1) / n
    return max(0., gini), relative[-max(1, n // 10):].sum(), relative[-max(1, n // 100):].sum()


def _verify(label, actual, expected):
    if not np.isclose(actual, expected, rtol=1e-10, atol=1e-7):
        raise ArithmeticError(f'{label} failed reconciliation: {actual} vs {expected}')


def _shock(s, month):
    if month >= s.shock_month and (s.shock == 'withdrawal' or month < s.shock_month + s.shock_duration):
        return s.shock
    return 'none'


def _trades(c, available, merchants, match, rng, fee_per_cc):
    """Customers choose a merchant with personal spending fit and finite stock."""
    ids = np.flatnonzero(merchants)
    if not len(ids):
        return 0., np.zeros_like(available)
    sellers = rng.choice(ids, size=len(available))
    orders = np.minimum(c.spending_need * match, available) * c.active * (sellers != np.arange(len(available)))
    if fee_per_cc > 0:
        # Cap a participant's fee outlay at one percent of monthly income.
        orders = np.minimum(orders, .01 * c.income / fee_per_cc)
    demand = np.bincount(sellers, weights=orders, minlength=len(available))
    # Merchants offer a finite basket worth three typical personal baskets.
    delivered = orders * np.minimum(1., 3 * c.spending_need / np.maximum(demand, 1e-12))[sellers]
    income = np.bincount(sellers, weights=delivered, minlength=len(available))
    return float(delivered.sum()), income - delivered


def _cash(s, month, c, wallets, locked, since, reserve, match, enabled):
    """Redeem only free opening holdings. Unpaid claims stay in the wallet and locked."""
    supply = wallets.sum()
    ready = (supply > 0 and supply >= s.gate and reserve > 0 and reserve / supply >= s.reserve_floor)
    wants = c.cash_need * (1 - .7 * match)
    # A broken promise can generate claims even when the exchange is closed.
    can_request = enabled and (s.redemption == 'promised' or (
        s.redemption != 'never' and ready and (s.daily_cap > 0 or s.redemption == 'open')))
    fresh = (wallets - locked) * wants * s.cash_demand * c.active * can_request
    claims = locked + fresh
    first = np.where(locked > 0, since, month)
    ids = np.flatnonzero(claims)
    result = settle_redemptions(
        dict(zip(ids, claims[ids])), dict(zip(ids, first[ids])), month, supply,
        reserve, s.reserve_target, reserve_floor=s.reserve_floor, gate=s.gate,
        daily_cap=(1. if s.redemption == 'open' else s.daily_cap) if enabled else 0.)
    paid = np.zeros_like(wallets)
    paid[ids] = list(result['redemption_fills'].values())
    pending = np.maximum(0., claims - paid)
    signal = np.zeros_like(wallets)
    if enabled:
        signal[ids] = (2 * paid[ids] / claims[ids] - 1) * wants[ids]
        signal = (1 - s.reach) * signal + s.reach * signal[c.peers].mean(axis=1)
    open_days = result['open_days'] if enabled and s.redemption != 'never' else 0
    return fresh.sum(), paid, result['reserve_out_redemptions'], pending, first, signal, open_days


def _earned(payments, n):
    credits = np.zeros(n)
    fraud = 0.
    certificates = 0
    for person, amount, invalid in payments:
        if amount < 0 or not isfinite(amount):
            raise ArithmeticError('Invalid reward')
        credits[person] += amount
        if invalid:
            fraud += amount
        else:
            certificates += 1
    return credits, fraud, certificates


def _run(s, draw):
    c = Community(s)
    n = s.population
    monetary = s.arm == 'kindact'
    platform = s.arm != 'conventional'
    wallets = np.zeros(n)
    holders = c.founders.copy() if s.launch == 'members' else np.ones(n, dtype=bool)
    if monetary and s.launch != 'empty' and holders.any():
        wallets[holders] = s.initial_supply / holders.sum()
    if monetary and s.launch == 'members' and not holders.any() and s.initial_supply:
        raise ValueError('Opening members have no wallets. Use equal distribution or empty launch.')
    reserve = s.initial_reserve if monetary and s.launch != 'empty' else 0.
    operating = s.initial_runway if platform else 0.
    claims = np.zeros(n)
    first = np.zeros(n, dtype=int)
    confidence = np.full(n, .6)
    rng = np.random.default_rng([s.seed, 8291])
    fit = rng.beta(2, 2, n)
    low = np.argsort(c.income)[:n // 5]
    high = np.argsort(c.income)[-n // 5:]
    match = fit * min(1., 4 * s.merchant_share * s.initial_adoption) if monetary else np.zeros(n)
    beginning = c.founders.copy()
    inventory = 0
    market = BuyerMarket(s) if monetary else None
    opening_reserve = reserve
    costs = recurring = 0.
    total_requested = total_paid = 0.
    for month in range(1, s.months + 1):
        shock = _shock(s, month)
        running = platform and shock not in ('outage', 'withdrawal')
        enabled = monetary and running
        funded = running and shock != 'funding_loss'
        before, liquid, bank = wallets.sum(), reserve, operating
        locked_before = claims.sum()
        # A temporary outage does not stop the economic clock. On permanent
        # withdrawal outstanding assets are frozen and separately reported.
        loss = wallets * (s.demurrage if shock != 'withdrawal' else 0.)
        wallets -= loss
        if shock != 'withdrawal':
            claims *= 1 - s.demurrage
        after_decay = claims.sum()
        supply = wallets.sum()
        quote = compute_exchange_rate(reserve, supply, s.reserve_target)
        availability = 0.
        if (enabled and s.redemption != 'never' and supply > 0 and supply >= s.gate
                and reserve > 0 and reserve / supply >= s.reserve_floor):
            limit = 1. if s.redemption == 'open' else 1 - (1 - s.daily_cap) ** 30
            availability = min(1., quote) * min(1., reserve * limit / max(quote * (supply + after_decay), 1e-12))
        useful = (match * (1 - s.fee_rate) + (1 - match) * availability * c.cash_need
                  * confidence) if enabled else np.zeros(n)
        metrics, payments, labor, merchants = c.step(
            month, wallets - claims, confidence.copy(), useful, shock, running)
        earnings, fraudulent, issued = _earned(payments, n)
        if monetary and issued != metrics['platform_resolved']:
            raise ArithmeticError('Every genuine platform completion needs one certificate')
        if not enabled and len(payments):
            raise ArithmeticError('No CC outside active Kindact')
        redeemed = np.zeros(n)
        new = paid = buys = grant = trade = access = fees = 0.
        open_days = 0
        receipts = market.sell(month, inventory, funded) if monetary else Sales()
        sales, sold = receipts.net, receipts.sold
        if enabled:
            match = fit * min(1., 4 * merchants.mean())
            new, redeemed, paid, claims, first, signal, open_days = _cash(
                s, month, c, wallets, claims, first, reserve, match, enabled)
            wallets -= redeemed
            reserve -= paid
            confidence = np.clip(confidence + .15 * signal + .05 * (.6 - confidence), 0, 1)
            rng = np.random.default_rng([s.seed, month, 813])
            trade, transfers = _trades(c, np.maximum(0., wallets - claims), merchants, match, rng, s.fee_rate * quote)
            wallets += transfers
            # These are explicit *fiat* fees. No burned CC is counted as USD.
            access = s.access_fee * c.active.sum()
            fees = access + s.fee_rate * trade * quote
            if funded and quote > 0 and s.buy_budget and c.active.any():
                # Model a budget ceiling, even if a large purchase budget is specified.
                contributions = np.minimum(s.buy_budget / c.active.sum(), .01 * c.income[c.active])
                buys = contributions.sum()
                wallets[c.active] += contributions / (1.03 * quote)
            reserve += buys + s.reserve_share * sales
            inventory += issued - sold
            wallets += earnings
        grant = s.monthly_grant if funded else 0.
        cost = 0.
        if platform and shock != 'withdrawal':
            cost = s.operating_cost + s.infrastructure_cost * c.active.sum()
            if monetary:
                cost += s.review_cost * s.verification * (issued + metrics['fraud_attempts'])
            else:
                cost *= s.coordination_cost_share
        earned = fees + (1 - s.reserve_share) * sales
        recurring += earned
        costs += cost
        operating += earned + grant - cost
        # Transfers settle after payouts. Keep the opening runway intact and
        # never treat grant income as earned surplus.
        transfer = 0.
        if enabled and s.replenish_reserve:
            surplus = operating - s.initial_runway
            if s.monthly_grant:
                surplus = min(surplus, recurring - costs)
            transfer = min(max(0., surplus), max(0., opening_reserve - reserve))
            operating -= transfer
            reserve += transfer
            recurring -= transfer
        # Track arrears, never silently assume a new lender or book negative cash.
        arrears = max(0., -operating)
        shortfall = max(0., arrears - max(0., -bank))
        if (wallets < -1e-8).any() or (wallets + 1e-8 < claims).any() or reserve < -1e-8:
            raise ArithmeticError('Invalid holdings')
        wallets = np.maximum(0., wallets)
        minted = buys / (1.03 * quote) if buys else 0.
        _verify('CC', wallets.sum(), before - loss.sum() - redeemed.sum() + earnings.sum() + minted)
        _verify('Claims', claims.sum(), after_decay + new - redeemed.sum())
        _verify('Reserve', reserve, liquid + sales * s.reserve_share + buys - paid + transfer)
        _verify('Operating account', operating, bank + earned + grant - cost - transfer)
        if inventory < 0:
            raise ArithmeticError('Duplicate credential sale')
        gini, top10, top1 = _distribution(wallets)
        backing = reserve / wallets.sum() if wallets.sum() else 0.
        breach = monetary and s.redemption != 'never' and wallets.sum() > 0 and backing < s.reserve_floor
        worked = c.platform_labor > 0
        hourly = earnings[worked] / c.platform_labor[worked]
        total_requested += new
        total_paid += redeemed.sum()
        yield dict(
            redemption_expected=monetary and s.redemption != 'never',
            open_months=int(availability > 0),
            open_days=open_days,
            service_ratio=total_paid / total_requested if total_requested else 1.,
            exchange_blocked=int(enabled and s.redemption != 'never' and availability == 0),
            cash_quote=quote,
            credible_reserve=max(0., reserve - s.reserve_floor * wallets.sum()),
            arm=s.arm, draw=draw, seed=s.seed, month=month, shock=shock, **metrics,
            reserve=reserve, supply=wallets.sum(), backing=backing, queue=claims.sum(),
            queue_decay=locked_before-after_decay, cash_paid=paid, withdrawals=new,
            redeemed_cc=redeemed.sum(), average_wait=(np.average(month + 1 - first, weights=claims)
                                                      if claims.sum() else 0.),
            earned_cc=earnings.sum(), fraudulent_cc=fraudulent, demurrage_cc=loss.sum(),
            purchase_cc=minted, trust=confidence.mean(), trade_cc=trade, usable=useful.mean(),
            sales_usd=sales, fees_usd=fees, purchases_usd=buys, grants=grant,
            gross_sales_usd=receipts.gross, provider_usd=receipts.gross-sales,
            renewal_attempts=receipts.due, renewals=receipts.repeat, first_sales=sold-receipts.repeat,
            reserve_transfer_usd=transfer,
            external_cash=grant+buys+sales, operating_cost=cost, operating_revenue=earned-transfer,
            operating_balance=max(0., operating), arrears=arrears, unfunded_cost=shortfall,
            operating_deficit=max(0., cost-earned+transfer), coverage=recurring/costs if costs else 1.,
            reserve_breach=bool(breach), issued=issued, sold=sold, inventory=inventory,
            gini=gini, top10=top10, top1=top1, poor_decay=loss[low].sum(),
            rich_decay=loss[high].sum(), poor_cashout_cc=redeemed[low].sum(),
            rich_cashout_cc=redeemed[high].sum(), poor_rewards=earnings[low].sum(),
            rich_rewards=earnings[high].sum(), early_balance=wallets[beginning].sum(),
            late_balance=wallets[~beginning].sum(), total_hours=labor.sum(),
            hourly_p10=np.quantile(hourly, .1) if hourly.size else 0.,
            hourly_p90=np.quantile(hourly, .9) if hourly.size else 0.,
            formal_participation=c.formal_ever.mean(), informal_participation=c.informal_ever.mean(),
            disabled=platform and not running,
        )


def compare(settings=Settings(), draws=1):
    """Use one independent seed per draw, shared by every arm and policy."""
    if type(draws) is not int or draws < 1:
        raise ValueError('Specify at least one draw')
    return pd.DataFrame.from_records(
        row for i in range(draws) for arm in ARMS
        for row in _run(replace(settings, arm=arm, seed=settings.seed+i), i+1))


STOCKS = set('''seed unmet active active_ties burnout_count supply backing reserve queue average_wait
    operating_balance arrears coverage inventory gini top10 top1 trust usable early_balance late_balance
    formal_participation informal_participation hourly_p10 hourly_p90 service_ratio redemption_expected cash_quote credible_reserve'''.split())


def summarize(monthly):
    """Terminal stocks, total flows and paired differences. Never pool across draws."""
    group = monthly.groupby(['draw', 'arm'], sort=False)
    output = group.agg({k: ('last' if k in STOCKS else 'sum') for k in monthly.columns
                        if k not in ('month', 'arm', 'draw', 'shock')}).copy()
    output['solvent'] = (output.unfunded_cost < 1e-8) & (output.reserve_breach == 0)
    output['external_dependency'] = (output.external_cash /
                                     (output.external_cash + output.fees_usd).replace(0, np.nan)).fillna(0.)
    output['local_cost_share'] = (output.fees_usd / output.operating_cost.replace(0, np.nan)).fillna(0.)
    output['operating_gap'] = output.operating_cost - output.operating_revenue
    output['reserve_change'] = (output.reserve - (group.reserve.first() + group.cash_paid.first()
                                - group.purchases_usd.first() - group.reserve_transfer_usd.first()))
    output['availability_ratio'] = output.open_months / group.size()
    output['daily_availability_ratio'] = output.open_days / (30 * group.size())
    output['sustainable'] = (output.solvent & (output.coverage >= 1.) &
                             (output.reserve_change >= -1e-8) & (output.service_ratio >= .95)
                             & (~output.redemption_expected | (output.availability_ratio >= .95))
                             & (output.disabled == 0))
    output['sustainable_daily'] = (output.sustainable &
                                   (~output.redemption_expected | (output.daily_availability_ratio >= .95)))
    output['without_sales_gap'] = output.operating_cost - output.fees_usd
    output['first_shortfall'] = monthly.month.where(monthly.unfunded_cost > 1e-8).groupby(
        [monthly.draw, monthly.arm]).min().fillna(0).astype(int)
    for k in ('benefit', 'resolved', 'volunteer_hours', 'paid_hours', 'unmet', 'harmed', 'total_hours'):
        for arm, prefix in [('conventional', 'delta_'), ('coordination', 'vs_coordination_')]:
            output[prefix+k] = output[k].sub(output[k].xs(arm, level='arm'), level='draw')
    return output.reset_index()


def sensitivity(settings=Settings(), draws=1):
    """Vary one policy or behavioural assumption at a time using matched draws."""
    variants = {
        'reference': {}, 'no rewards': dict(reward=0.), 'double reward': dict(reward=settings.reward*2),
        'no external cash': dict(monthly_grant=0., buy_budget=0., external_budget=0.),
        'no grants': dict(monthly_grant=0.), 'no decay': dict(demurrage=0.),
        'no redemption': dict(redemption='never'), 'unlimited daily cap': dict(redemption='open'),
        'half buyer budget': dict(external_budget=settings.external_budget/2),
        'all sales to reserve': dict(reserve_share=1.), 'all sales to operations': dict(reserve_share=0.),
        'high manipulation': dict(strategic_share=.25), 'low uptake': dict(initial_adoption=.1),
        'no merchants': dict(merchant_share=0.), 'no initial funding': dict(launch='empty', initial_runway=0.),
        **{f'theory {t}': dict(theory=t) for t in THEORIES if t != settings.theory},
    }
    if settings.renewal_rate:
        variants['no renewals'] = dict(renewal_rate=0.)
        alternative = 'shared' if settings.renewal_budget == 'additional' else 'additional'
        variants[f'{alternative} renewal budget'] = dict(renewal_budget=alternative)
    if settings.replenish_reserve:
        variants['no transfers'] = dict(replenish_reserve=False)
    if settings.access_fee:
        variants['no membership fee'] = dict(access_fee=0.)
        variants['no direct fee deterrence'] = dict(fee_deterrence=0.)
    return pd.concat([summarize(compare(replace(settings, **opts), draws)).assign(variant=name)
                      for name, opts in variants.items()], ignore_index=True)
