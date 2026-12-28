"""Transfers between existing wallets and single-sale work credentials."""
from dataclasses import replace
from math import fsum

from kindact_sim.types import AgentType


def trade(agents, spendable, rng, fee_rate, access=1.):
    """Match one merchant offer to a funded customer, without using locked CC."""
    customers = [a.id for a in agents if a.agent_type in (AgentType.CONTRIBUTOR, AgentType.PANICKER)
                 and spendable[a.id] > 0]
    transfers = []
    for merchant in agents:
        if not customers:
            break
        if merchant.agent_type != AgentType.MERCHANT:
            continue
        i = int(rng.integers(len(customers)))
        payer = customers[i]
        offer = access * rng.uniform(0, 20) * merchant.activity_level * merchant.acceptance_willingness
        amount = min(spendable[payer], offer)
        if amount <= 0:
            continue
        fee = amount * fee_rate
        spendable[payer] -= amount
        spendable[merchant.id] += amount - fee
        transfers.append((payer, merchant.id, amount, fee))
        if spendable[payer] == 0:
            customers[i] = customers[-1]
            customers.pop()
    return transfers


def _community_buyer(agents, multiplier, rng):
    """Community fiat and CC demand share one monthly opportunity."""
    if multiplier <= 0:
        return None
    interested = []
    for a in agents:
        if a.agent_type == AgentType.IMPACT_BUYER and a.confidence > 0.4:
            probability = 0.015 * a.confidence
        elif a.agent_type == AgentType.CONTRIBUTOR and a.confidence > 0.7:
            probability = 0.005 * (a.confidence - 0.5)
        else:
            continue
        if rng.random() < probability * multiplier * a.activity_level:
            interested.append(a.id)
    if interested:
        return interested[int(rng.integers(len(interested)))]
    return None


def sell_hypercerts(portfolio, agents, spendable, params, rng, month, exchange_rate):
    """Sell existing inventory once. The two fiat channels share a monthly budget.

    The market intensity is a Poisson mean, independent of supply. A community
    buyer paying in CC burns the quoted fiat equivalent at the prevailing rate.
    No affordable credential, buyer or positive quote means no transaction.
    """
    budget = params.get('hypercert_budget', 25_000.0)
    min_price = params.get('hypercert_min_price', 100.0)
    max_price = params.get('hypercert_max_price', 2000.0)
    if 'hypercert_avg_price' in params and 'hypercert_min_price' not in params:
        max_price = params['hypercert_avg_price']
        min_price = max_price * 0.1

    unsold = [i for i, cert in enumerate(portfolio) if not cert.sold]
    sold_count = len(portfolio) - len(unsold)
    track_record = sold_count / (sold_count + 10)
    network_scale = min(1.0, (len(agents) / 500) ** 0.5)
    maturity = min(1.0, (month / 24) ** 0.5)
    quote = min_price + (max_price - min_price) * track_record * maturity
    expected = params['hypercert_sale_prob'] * network_scale * (0.1 + 0.9 * track_record)

    sales = {}
    if (unsold and budget > 0 and expected > 0 and quote > 0
            and month > params.get('hypercert_no_sale_months', 5)):
        for _ in range(min(len(unsold), rng.poisson(expected))):
            price = quote * max(0.3, min(5.0, rng.lognormal(0, 0.6)))
            if price > budget:
                continue
            # Swap-pop gives an unbiased draw without replacement.
            j = int(rng.integers(len(unsold)))
            idx = unsold[j]
            unsold[j] = unsold[-1]
            unsold.pop()
            sales[idx] = replace(portfolio[idx], sold=True, sold_at=month,
                                 sale_price=price, channel='market')
            budget -= price
    market_sales = len(sales)
    market_fiat = fsum(cert.sale_price for cert in sales.values())

    community_fiat = cc_burn = 0.0
    if unsold and quote > 0:
        buyer = _community_buyer(agents, params.get('community_buyer_multiplier', 1.0), rng)
        if buyer is not None:
            idx = unsold[int(rng.integers(len(unsold)))]
            price = quote * max(0.2, min(3.0, rng.lognormal(-0.2, 0.5)))
            if rng.random() < params.get('hypercert_cc_fraction', 0.0):
                if exchange_rate > 0 and price / exchange_rate <= spendable[buyer]:
                    cc_burn = price / exchange_rate
                    spendable[buyer] -= cc_burn
            elif price <= budget:
                community_fiat = price
            if cc_burn or community_fiat:
                sales[idx] = replace(portfolio[idx], sold=True, sold_at=month, buyer_id=buyer,
                                     sale_price=community_fiat, sale_cc=cc_burn, channel='community')
    return {
        'sold_hypercerts': sales,
        'hc_sold_count': len(sales),
        'hc_sold_total': sold_count + len(sales),
        'hc_market_sales': market_sales,
        'hc_community_sales': len(sales) - market_sales,
        'reserve_in_market': market_fiat,
        'reserve_in_community': community_fiat,
        'hypercert_fiat_sales': market_fiat + community_fiat,
        'hypercert_cc_burn': cc_burn,
    }
