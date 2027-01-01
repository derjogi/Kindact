"""Vectorised aggregate stress model. Money USD, tokens CC, 30 days/month."""

from types import SimpleNamespace

import numpy as np

POLICIES = ("curve", "capped")


def ratio(a, b):
    return np.divide(a, b, where=b > 0, out=np.zeros(np.broadcast_shapes(np.shape(a), np.shape(b))))


def quote(r, s, target, capped):
    b = ratio(r, s)
    rate = b + (1 - b) * np.minimum(1, r / target) ** 2
    return np.where(s > 0, np.where(capped, np.minimum(b, 1), rate), 0.0)


def scale_eligible(s, p):
    return (s >= p.gate) | getattr(p, "activated", False)


def gate_open(r, s, p):
    return (s > 0) & scale_eligible(s, p) & (r > 0) & (r >= p.floor * s) & (p.outage == 0) & (p.cap > 0)


def settle(r, s, q, p, capped):
    """Pro-rata clearing. Return total CC, USD, open flag. q is already locked in s."""
    price = quote(r, s, p.target, capped)
    opened = gate_open(r, s, p)
    burn = np.where(opened, np.minimum(q, ratio(r * p.cap, price)), 0.0)
    paid = price * burn
    if np.any((paid > p.cap * r + 1e-8) | (burn > q + 1e-8)):
        raise ArithmeticError("Daily cap or locked balance exceeded")
    return burn, paid, opened


def check(a, b, msg):
    if not np.allclose(a, b, rtol=2e-10, atol=1e-6):
        raise ArithmeticError(msg)


def parameters(cases, month):
    settings = [c.at(month) for c in cases]
    p = SimpleNamespace(
        **{
            key: np.array([getattr(s, key) for s in settings], dtype=float)[:, None, None]
            for key in vars(settings[0])
        }
    )
    for key, x in vars(p).items():
        if np.any(~np.isfinite(x) | (x < 0)):
            raise ValueError(f"Invalid {key}")
    for key in (
        "cap",
        "floor",
        "decay",
        "miss",
        "intrinsic",
        "merchants",
        "repeat_spend",
        "paid_access",
        "tx_fee",
        "rush",
        "spec_exit",
        "loss",
        "outage",
        "seasonality",
    ):
        if np.any(getattr(p, key) > 1):
            raise ValueError(f"{key} must be a fraction")
    if np.any((p.target <= 0) | (p.cert_price <= 0) | (p.gate <= 0)):
        raise ValueError("target, cert_price and gate must be positive")
    return p


def simulate(cases, n=256, months=36, seed=271828, *, latch=False):
    """Return metrics shaped [scenario, policy, draw] plus month-end medians."""
    if not cases or n < 1 or months < 1:
        raise ValueError("Positive counts required")
    shape = (len(cases), 2, n)
    capped = np.array([False, True])[None, :, None]
    p = parameters(cases, 0)
    z = np.zeros(shape)
    r, active, capital = p.reserve + z, p.people + z, p.capital + z
    # Opening balances represent a snapshot of prior activity, never new issuance.
    user, shop, spec = 0.70 * p.supply + z, 0.20 * p.supply + z, 0.10 * p.supply + z
    q, stock, previous, rep = z.copy(), z.copy(), z.copy(), z + 1
    total = {
        key: z.copy()
        for key in [
            "closed_days",
            "days_blocked",
            "work_units",
            "trade_cc",
            "hc_usd",
            "fraud_cc",
            "paid_usd",
            "queue_decay_cc",
            "buy_usd",
            "requested_cc",
            "redeemed_cc",
            "work_mint_cc",
            "buy_mint_cc",
            "decay_cc",
            "fee_cc",
            "cc_cert_burn",
            "cert_fiat_count",
            "cert_cc_count",
            "asset_loss_usd",
            "unissued_cc",
            "turnaways",
            "open_days_with_queue",
            "peak_queue_share",
            "peak_gap_usd",
            "bootstrap_days",
            "floor_days",
        ]
    }
    paths = []

    def observe():
        s = user + shop + spec + q
        e = quote(r, s, p.target, capped)
        gap = np.where(e * s - r > 1e-7, e * s - r, 0.0)
        share = ratio(q, s)
        total["peak_gap_usd"] = np.maximum(total["peak_gap_usd"], gap)
        total["peak_queue_share"] = np.maximum(total["peak_queue_share"], share)
        state = {
            "reserve_usd": r,
            "supply_cc": s,
            "backing": ratio(r, s),
            "quote": e,
            "queue_share": share,
            "active": active,
            "queued_cc": q,
            "gap_usd": gap,
            "end_open": gate_open(r, s, p).astype(float),
            "inventory": stock,
        }
        paths.append({k: np.median(v, axis=2) for k, v in state.items()})
        return state

    # Optional one-time qualification keeps the backing and outage checks.
    activated = (p.supply + z >= p.gate) & latch
    p.activated = activated
    opening = observe()

    # Innovations are shared even across scenarios. No policy-dependent RNG calls.
    def rng(m, k):
        return np.random.default_rng([seed, m, k]).standard_normal((1, 1, n))

    def noise(m, k, sd):
        return np.clip(np.exp(sd * rng(m, k) - 0.5 * sd**2), 0.25, 3.0)

    dedication = noise(0, 1, 0.17)
    buyers = noise(0, 2, 0.28)
    liquidity_need = noise(0, 3, 0.23)
    network = noise(0, 4, 0.21)
    for m in range(1, months + 1):
        p = parameters(cases, m)
        start_s = user + shop + spec + q
        if latch:
            activated |= start_s >= p.gate
        p.activated = activated
        start_r, start_q = r, q
        loss = r * p.loss
        r = r - loss
        rate = quote(r, start_s, p.target, capped)
        availability = gate_open(r, start_s, p)
        access = availability * np.minimum(1, rate / 0.25) * (1 - ratio(q, start_s))
        accept = np.minimum(1, network * p.merchants * (0.25 + 0.75 * access) * rep * p.trust)
        utility = 0.50 * accept + 0.50 * access
        # Work and review competition. Units above available review slots do not start.
        season = 1 + p.seasonality * np.sin(2 * np.pi * (m - 1) / 12)
        reward = p.reward * (1 + p.reward_growth) ** (m - 1)
        # Contributors can see last month's available matching funds before offering work.
        budget_coverage = np.where(
            p.match > 0, np.minimum(1, ratio(previous, p.match * active * p.work * season * reward)), 1.0
        )
        willingness = np.minimum(1, p.intrinsic * dedication + (1 - p.intrinsic) * utility * budget_coverage)
        offered = np.rint(active * p.work * willingness * season * noise(m, 1, 0.12) * p.trust)
        attempts = np.rint(active * p.work * p.attempt_rate * noise(m, 2, 0.25))
        served = np.minimum(offered + attempts, np.floor(p.verification_slots))
        valid = np.rint(served * ratio(offered, offered + attempts))
        bad = np.minimum(
            served - valid, np.floor((served - valid) * p.miss + np.clip(0.5 + 0.32 * rng(m, 3), 0, 0.999))
        )
        desired = (valid + bad) * reward
        minted = np.where(p.match > 0, np.minimum(desired, ratio(previous, p.match)), desired)
        fraud = minted * ratio(bad, valid + bad)
        user = user + minted
        # Last month's eligible inventory, no allocation to false approvals.
        units = np.floor(p.bids * buyers * rep * p.trust * noise(m, 4, 0.30))
        price = p.cert_price * noise(m, 5, 0.15)
        fiat_count = np.minimum(stock, np.minimum(units, np.floor(p.budget / price)))
        previous = fiat_count * price
        stock = stock - fiat_count
        r = r + previous
        cc_count = np.minimum(
            stock,
            np.minimum(np.floor(active * p.cc_cert_rate * rep * noise(m, 6, 0.2)), np.floor(user / 100)),
        )
        cc_burn = 100 * cc_count
        user = user - cc_burn
        stock = stock - cc_count + valid
        # Fees and real two-sided payments. Both directions draw from free wallets.
        fees = np.minimum(user, 10 * np.floor(active * p.paid_access * rep * noise(m, 7, 0.2)))
        user = user - fees
        sales = np.minimum(user, np.minimum(user * 0.12, active * 35) * accept)
        hiring = shop * p.repeat_spend * accept
        user = user - sales + hiring * (1 - p.tx_fee)
        shop = shop - hiring + sales * (1 - p.tx_fee)
        fees = fees + p.tx_fee * (sales + hiring)
        # Finite external subscriptions. Purchases neither count as work nor certificate sales.
        supply = user + shop + spec + q
        if latch:
            activated |= supply >= p.gate
        price = quote(r, supply, p.target, capped)
        spend = p.subscription * rep * p.trust * noise(m, 8, 0.35) * np.clip(1 - price, 0, 1)
        buy = np.where(gate_open(r, supply, p) & (price > 0), np.minimum(spend, capital), 0)
        buy_cc = ratio(buy, price * (1 + p.premium))
        capital = capital - buy
        r = r + buy
        spec = spec + buy_cc
        # Requests are locked once. With no eligibility by scale, no new requests.
        supply = user + shop + spec + q
        eligible = scale_eligible(supply, p)
        need = p.cash_need * liquidity_need * noise(m, 9, 0.17)
        calls = []
        for balance, mult, extra in ((user, 1, 0), (shop, 3, 0), (spec, 1.3, p.spec_exit)):
            fraction = 1 - (1 - np.minimum(1, need * mult)) * (1 - p.rush) * (1 - extra)
            calls.append(np.where(eligible, balance * fraction, 0))
        user, shop, spec = user - calls[0], shop - calls[1], spec - calls[2]
        requests = sum(calls)
        q = q + requests
        total["peak_queue_share"] = np.maximum(total["peak_queue_share"], ratio(q, supply))
        paid, redeemed, q_decay, decay = z, z, z, z
        factor = (1 - p.decay) ** (1 / 30)
        # All new flows enter on day 1. Each day one batch clears, then all balances decay.
        for _ in range(30):
            burn, cash, opened = settle(r, supply, q, p, capped)
            total["closed_days"] += ~opened
            total["days_blocked"] += ~opened & (q > 1e-9)
            total["bootstrap_days"] += ~scale_eligible(supply, p)
            total["floor_days"] += scale_eligible(supply, p) & (r < p.floor * supply)
            total["open_days_with_queue"] += opened & (q > burn + 1e-9)
            paid, redeemed = paid + cash, redeemed + burn
            r = r - cash
            supply = supply - burn
            q = q - burn
            q_decay = q_decay + q * (1 - factor)
            decay = decay + supply * (1 - factor)
            supply = supply * factor
            q = q * factor
        user, shop, spec = [val * (1 - p.decay) for val in (user, shop, spec)]
        check(user + shop + spec + q, supply, "Wallet reconciliation")
        check(start_s + minted + buy_cc - fees - cc_burn - redeemed - decay, supply, "CC ledger")
        check(start_r + previous + buy - loss - paid, r, "Fiat ledger")
        check(start_q + requests - redeemed - q_decay, q, "Locked queue ledger")
        for balance in (user, shop, spec, q, r, stock, capital):
            if np.any(~np.isfinite(balance) | (balance < -1e-7)):
                raise ArithmeticError("Negative or nonfinite balance")
        if np.any(previous > p.budget + 1e-7):
            raise ArithmeticError("Buyer overspend")
        for k, v in {
            "work_units": valid,
            "trade_cc": sales + hiring,
            "hc_usd": previous,
            "fraud_cc": fraud,
            "paid_usd": paid,
            "queue_decay_cc": q_decay,
            "buy_usd": buy,
            "requested_cc": requests,
            "redeemed_cc": redeemed,
            "work_mint_cc": minted - fraud,
            "buy_mint_cc": buy_cc,
            "decay_cc": decay,
            "fee_cc": fees,
            "cc_cert_burn": cc_burn,
            "cert_fiat_count": fiat_count,
            "cert_cc_count": cc_count,
            "asset_loss_usd": loss,
            "unissued_cc": desired - minted,
            "turnaways": offered + attempts - served,
        }.items():
            total[k] += v
        rep = np.clip(0.75 * rep + 0.25 * (1 - ratio(bad, served) - 0.5 * ratio(q, supply)), 0.1, 1)
        joins = p.recruitment * noise(m, 10, 0.23) * (0.55 + 0.45 * utility) * rep * p.trust
        exits = p.churn + 0.025 * (1 - utility) + 0.04 * (1 - rep)
        active = np.maximum(0, np.rint(active * (1 + joins - exits)))
        state = observe()
    check(total["requested_cc"], total["redeemed_cc"] + total["queue_decay_cc"] + q, "Queue totals")
    check(
        total["work_units"],
        total["cert_fiat_count"] + total["cert_cc_count"] + stock,
        "Certificate inventory",
    )
    check(
        opening["supply_cc"] + total["work_mint_cc"] + total["fraud_cc"] + total["buy_mint_cc"],
        total["decay_cc"]
        + total["redeemed_cc"]
        + total["fee_cc"]
        + total["cc_cert_burn"]
        + state["supply_cc"],
        "Final CC totals",
    )
    check(
        opening["reserve_usd"] + total["buy_usd"] + total["hc_usd"],
        r + total["paid_usd"] + total["asset_loss_usd"],
        "Final reserve totals",
    )
    fill = np.where(total["requested_cc"] > 0, ratio(total["redeemed_cc"], total["requested_cc"]), np.nan)
    return dict(**state, fill_rate=fill, **total), paths
