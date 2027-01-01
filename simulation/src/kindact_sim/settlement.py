"""Daily fiat settlement inside a monthly simulation.

Pending CC are a *locked subset* of wallet balances, not a second stock.
All demand is submitted at the start of the settlement window. This makes
daily pro rata clearing equivalent to applying one common fill fraction to
every claimant after the last day, avoiding a loop over agents per day.
"""
from math import fsum, isclose, isfinite

from kindact_sim.state import BOOTSTRAP_SUPPLY, compute_exchange_rate, exchange_open


def opening_claims(queue, balances, decay):
    """Decay each pending claim by the same factor as its owner's wallet."""
    claims, since = {}, {}
    for entry in queue:
        owner = entry['agent_id']
        amount = entry['amount'] * decay
        if owner in claims or owner not in balances or not 0 <= amount <= balances[owner]:
            raise ValueError(f"Invalid or duplicate redemption claim for agent {owner}")
        if amount > 0:
            claims[owner] = amount
            since[owner] = entry['timestep']
    return claims, since


def settle_redemptions(claims, since, month, supply, reserve, target, *,
                       reserve_floor=0.05, daily_cap=0.01, days=30, gate=BOOTSTRAP_SUPPLY):
    """Clear at each day's opening rate and enforce the cap in fiat.

    Month-end work and fiat inflows are booked after clearing, never drawn
    upon in advance. If a day ends below a gate, subsequent days are paused.
    """
    if not (isfinite(gate) and gate >= 0 and 0 <= daily_cap <= 1 and 0 <= reserve_floor <= 1 and type(days) is int and days > 0):
        raise ValueError("Invalid daily redemption cap, reserve floor or day count")
    if any(not isfinite(amount) or amount < 0 for amount in claims.values()):
        raise ValueError("Redemption requests must be finite and nonnegative")
    desired = fsum(claims.values())
    remaining = desired
    payouts = []
    open_days = 0
    floor_paused = False
    for day in range(days):
        if supply < gate:
            break
        if not exchange_open(supply, reserve, reserve_floor, gate=gate):
            floor_paused = True
            break
        if daily_cap == 0:
            break
        price = compute_exchange_rate(reserve, supply, target)
        if price <= 0:
            break
        # All claims arrive together. Once the queue empties the remaining
        # days have the same opening balances, even when nobody asked for cash.
        if remaining <= 0:
            open_days += days - day
            break
        open_days += 1
        settled = min(remaining, reserve * daily_cap / price)
        if remaining - settled == remaining:
            break  # Below floating-point resolution. Never pay fiat without a CC debit.
        fiat = settled * price
        remaining -= settled
        supply -= settled
        reserve -= fiat
        payouts.append(fiat)

    fraction = remaining / desired if desired else 0.0
    pending = {aid: amount * fraction for aid, amount in claims.items()}
    fills = {aid: amount - pending[aid] for aid, amount in claims.items()}
    redeemed = fsum(fills.values())
    if not isclose(redeemed + remaining, desired, abs_tol=1e-8):
        raise ArithmeticError("Redemption clearing failed to conserve claims")
    return {
        'desired_redemptions': desired,
        'redemptions': redeemed,
        'reserve_out_redemptions': fsum(payouts),
        'redemption_days': len(payouts),
        'open_days': open_days,
        'floor_paused': floor_paused,
        'redemption_fills': fills,
        'redemption_queue': [
            {'agent_id': aid, 'amount': amount, 'timestep': since.get(aid, month)}
            for aid, amount in pending.items() if amount > 0
        ],
    }
