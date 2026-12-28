from math import fsum

import numpy as np

from kindact_sim.behaviour import opportunities, probability
from kindact_sim.market import sell_hypercerts, trade
from kindact_sim.settlement import opening_claims, settle_redemptions
from kindact_sim.state import BOOTSTRAP_SUPPLY, exchange_open
from kindact_sim.types import AgentType
from kindact_sim.scenarios import SCENARIOS, apply_events


def compute_dynamic_issue_rate(
    n_active_users: int,
    total_issues: int,
    base_rate: float = 2.0,
    issues_per_user_target: float = 5.0,
) -> float:
    """Compute issues/user/month based on platform saturation.

    Early (few issues): users create their own → high rate (~base_rate).
    Growing: new issues satisfy multiple users ("sharing") → rate declines.
    Saturated: old issues lose relevance slowly, trickle of new ones.

    Uses sublinear scaling on total_issues to model that older issues
    gradually lose relevance as the community evolves.
    """
    if n_active_users == 0:
        return base_rate

    # Sublinear effective pool: older issues lose relevance
    effective_pool = total_issues ** 0.85

    # How saturated are users' interests?
    desired = n_active_users * issues_per_user_target
    saturation = min(1.0, effective_pool / desired) if desired > 0 else 0.0

    # High rate when unsaturated, drops to ~5% of base at full saturation
    rate = base_rate * (1.0 - saturation * 0.95)
    return max(base_rate * 0.05, rate)


def _get_run_rng(_params: dict, s: dict) -> np.random.Generator:
    """Return the rng for the current cadCAD run, creating it lazily.

    A single shared rng pre-built in config would start from an identical state
    in every run (cadCAD copies/pickles params per run), making Monte Carlo runs
    identical. Instead we seed per run from base_seed + run_index so each run is
    an independent but reproducible stream. The created rng is cached on _params
    so that this run's later substeps and mechanisms reuse the same stream.
    """
    rng = _params.get('rng')
    run = s.get('run', s.get('subset', 0))
    if rng is None or _params.get('_rng_run', run) != run:
        rng = np.random.default_rng(_params.get('_base_seed', 42) + run)
        _params.update(rng=rng, _rng_run=run)
    return rng


def _speculate(agent, params, s, available, rng):
    """Return fiat committed and CC tendered. Locked CC cannot be resold."""
    rate = s['exchange_rate']
    if rate <= 0 or s['supply'] < BOOTSTRAP_SUPPLY:
        return 0.0, 0.0

    # Compare convergence toward par after demurrage with the opportunity
    # cost of holding cash for this agent's intended horizon.
    exit_rate = rate + agent.confidence * (1.0 - rate)
    opportunity = 1.0 + params.get('risk_free_rate', 0.0033)
    present_value = exit_rate * ((1.0 - s['demurrage_rate']) / opportunity) ** agent.holding_horizon
    buy_price = rate * (1.0 + params.get('buy_premium', 0.03))
    edge = present_value / buy_price - 1.0 - 0.15 * (1.0 - agent.risk_tolerance)
    reserve = s['reserve_fiat']
    if (edge > 0 and exchange_open(s['supply'], reserve, params.get('reserve_floor', 0.05))
            and params.get('daily_redemption_cap', 0.01) > 0):
        readiness = min(1.0, (reserve / 100_000) ** 0.5)
        liquidity = min(1.0, reserve / (agent.balance * rate + 1000))
        conviction = max(0.0, (agent.confidence - 0.5) * 2) * (0.5 + agent.risk_tolerance)
        size = (rng.uniform(50, 200) * min(1.0, edge / 0.3) * conviction * readiness
                * liquidity * params.get('speculation_intensity', 0.4) * agent.activity_level)
        budget = max(0.0, params.get('speculator_budget', 1000.0) - agent.fiat_spent)
        return min(budget, size), 0.0
    if present_value < rate:
        exit_share = min(1.0, 0.3 + 0.5 * (1.0 - agent.risk_tolerance))
        return 0.0, available * exit_share
    return 0.0, 0.0


def _sample_ids(agents, fraction, rng):
    n = int(fraction * len(agents))
    return {agents[i].id for i in rng.choice(len(agents), size=n, replace=False)} if n else set()


def _concentrate(holders, spendable, target):
    """Consolidate existing, unlocked CC with the largest holder; never mint."""
    moved_cc = {}
    if not holders or target <= 0:
        return None, 0.0, moved_cc
    whale = max(holders, key=lambda a: spendable[a.id]).id
    other = [a.id for a in holders if a.id != whale]
    pool = fsum(spendable[aid] for aid in other)
    if pool > 0 and spendable[whale] < target:
        fraction = min(1.0, (target - spendable[whale]) / pool)
        for aid in other:
            moved = spendable[aid] * fraction
            spendable[aid] -= moved
            spendable[whale] += moved
            if moved:
                moved_cc[aid] = moved
    return whale, min(target, spendable[whale]), moved_cc


def agent_decisions(_params: dict, substep: int, sH: list, s: dict, **kwargs) -> dict:
    """Collect spendable balances, transfers and claims before any payouts.

    Prior state is read-only. Work and reserve purchases are credited at close,
    so neither can be spent in the month they are earned.
    """
    month = s['timestep'] + 1
    rng = _get_run_rng(_params, s)
    scenario = _params.get('_scenario') or SCENARIOS.get(_params.get('_scenario_name'))
    params = apply_events(scenario, _params, month, state=s) if scenario else _params
    policy = params.get('cashout_policy', 0)
    if policy == 1:  # Never offered. No market bids, new claims or settlement.
        params = dict(params, daily_redemption_cap=0.)
    agents = sorted(s['agents'], key=lambda a: a.id)
    members = [a for a in agents if not a.exited]
    active = [a for a in members if a.activity_level >= 0.1]
    leaving = _sample_ids(members, params.get('_exit_fraction', 0.0), rng)
    shocked = _sample_ids(active, params.get('_confidence_shock', 0.0), rng)
    panicking = shocked | {a.id for a in active if a.is_panicking}

    decay = 1 - s['demurrage_rate']
    opening = {a.id: a.balance * decay for a in agents}
    if len(opening) != len(agents):
        raise ValueError("Duplicate wallet ID")
    queue = s.get('redemption_queue', [])
    claims, since = opening_claims(queue, opening, decay)
    carried = fsum(claims.values())
    free = {aid: balance - claims.get(aid, 0.0) for aid, balance in opening.items()}
    supply = s['supply'] * decay
    accepts_claims = policy != 1 and s['supply'] >= BOOTSTRAP_SUPPLY
    price = s['exchange_rate'] * (1 + params.get('buy_premium', 0.03))

    whale_event = params.get('_whale_dump')
    whale = None
    whale_amount = 0.0
    whale_transfers = {}
    if whale_event and accepts_claims:
        whale, whale_amount, whale_transfers = _concentrate(
            active, free, supply * whale_event['pct_supply'])

    reward = params['reward_per_issue'] * s.get('reward_multiplier', 1.0)
    issue_rate = compute_dynamic_issue_rate(
        len(active), s.get('total_issues_created', 0), params['issues_per_user_month'],
        params.get('issues_per_user_target', 5.0))
    behavioural = params.get('behavioural_work', 0)
    feasible, raw_offers = {}, {}
    if behavioural:
        eligible = [a for a in active if a.id not in leaving and a.id not in panicking and a.id != whale]
        feasible, raw_offers, usable, choice = opportunities(params, s, eligible, issue_rate)
    workers = []
    earnings = {}
    purchases = {}
    fees = fraud = 0.0
    participants = []
    for a, fee_roll in zip(members, rng.random(len(members))):
        aid = a.id
        if a.activity_level < 0.1 and aid not in leaving:
            continue
        if aid in leaving or aid == whale:
            request = whale_amount if aid == whale else free[aid]
        else:
            if fee_roll < params.get('access_fee_fraction', 0.05) * a.activity_level:
                fee = min(free[aid], params.get('access_fee_amount', 10.0))
                free[aid] -= fee
                fees += fee
            request = free[aid] if aid in panicking else 0.0

        if aid not in leaving and aid not in panicking and aid != whale:
            participants.append(a)
            if a.agent_type in (AgentType.CONTRIBUTOR, AgentType.PANICKER):
                if behavioural:
                    open_now = params['daily_redemption_cap'] > 0 and exchange_open(
                        s['supply'], s['reserve_fiat'], params['reserve_floor'])
                    if open_now or policy == 3:
                        reliance = a.cash_preference * params['cashout_reliance'] if policy else 1.
                        request = free[aid] * params['worker_cashout'] * reliance
                    chance = probability(
                        a, reward, usable[aid], params['reward_reference'],
                        crowd_share=params['crowd_share'], neutral_share=params['neutral_share'],
                        crowd_strength=params['crowd_strength'])
                    # Same task-level draws across different response assumptions.
                    count = int((choice.random(feasible[aid]) < chance).sum())
                else:
                    willingness = a.acceptance_willingness if a.agent_type == AgentType.CONTRIBUTOR else 0.5
                    count = rng.poisson(issue_rate * a.activity_level * willingness)
                if count:
                    workers.extend([aid] * count)
                    earnings[aid] = count * reward
            elif a.agent_type == AgentType.MERCHANT and accepts_claims:
                request = free[aid] * rng.uniform(0.1, 0.4)
            elif a.agent_type == AgentType.SPECULATOR:
                fiat, request = _speculate(a, params, s, free[aid], rng)
                if fiat > 0:
                    purchases[aid] = fiat
            elif a.agent_type == AgentType.FRAUDSTER:
                if rng.random() < (1 - params['verification_quality']) * a.activity_level:
                    earnings[aid] = rng.uniform(1, 3) * reward
                    fraud += earnings[aid]  # Failed verification never creates saleable work.

        if accepts_claims and request > 0:
            claims[aid] = claims.get(aid, 0.0) + request
            free[aid] -= request

    transfers = trade(participants, free, rng, params.get('transaction_fee_rate', 0.0),
                      params.get('merchant_access', 1.))
    trade_fees = fsum(fee for _, _, _, fee in transfers)
    sales = sell_hypercerts(s['hypercert_portfolio'], participants, free, params, rng,
                            month, s['exchange_rate'])
    clearing = settle_redemptions(
        claims, since, month, supply - fees - trade_fees - sales['hypercert_cc_burn'],
        s['reserve_fiat'], s['r_target'], reserve_floor=params.get('reserve_floor', 0.05),
        daily_cap=params.get('daily_redemption_cap', 0.01), days=params.get('days_per_month', 30))

    pending = {entry['agent_id']: entry['amount'] for entry in clearing['redemption_queue']}
    closing = {aid: free[aid] + pending.get(aid, 0.0) + earnings.get(aid, 0.0)
               for aid in opening}
    for aid, fiat in purchases.items():
        closing[aid] += fiat / price

    return {
        **sales, **clearing,
        'work_minting': len(workers) * reward,
        'fraud_minting': fraud,
        'access_fee_burn': fees,
        'transaction_fee_burn': trade_fees,
        'trade_volume_cc': fsum(amount for _, _, amount, _ in transfers),
        'trade_count': len(transfers),
        'transfers': transfers,
        'demurrage_burn': s['supply'] * s['demurrage_rate'],
        'queue_decay': fsum(entry['amount'] for entry in queue) * s['demurrage_rate'],
        'new_redemptions': clearing['desired_redemptions'] - carried,
        'reserve_purchases': fsum(purchases.values()),
        'reserve_mint_cc': fsum(fiat / price for fiat in purchases.values()),
        'new_agents_count': int(rng.poisson(params['growth_rate'])),
        'issues_created_count': len(workers),
        'verified_workers': workers,
        'work_done': set(workers),
        'work_offered': {aid for aid, n in feasible.items() if n},
        'eligible_workers': set(raw_offers),
        'raw_recipients': {aid for aid, n in raw_offers.items() if n},
        'raw_offers': sum(raw_offers.values()),
        'feasible_offers': sum(feasible.values()),
        'closing_balances': closing,
        'agent_updates': [(aid, closing[aid] - opening[aid]) for aid in opening],
        'earnings': earnings,
        'purchases': purchases,
        'shocked': shocked,
        'leaving': leaving,
        'panicking': panicking,
        'confidence_shock': params.get('_confidence_shock', 0.0),
        'exit_requests': len(leaving),
        'whale_dump': bool(whale_event),
        'whale_id': whale,
        'whale_transfers': whale_transfers,
        'whale_requested_cc': whale_amount,
        'whale_redeemed_cc': (whale_amount * clearing['redemptions'] / clearing['desired_redemptions']
                              if clearing['desired_redemptions'] else 0.0),
        '_effective_issue_rate': issue_rate,
    }
