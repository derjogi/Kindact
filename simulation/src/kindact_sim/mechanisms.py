"""cadCAD state updates. Stage 1 books flows, stage 2 closes individual wallets."""
from collections import Counter
import copy
from math import fsum, isclose, isfinite

from kindact_sim.types import Agent, AgentType, Hypercert, Phase
from kindact_sim.state import compute_exchange_rate, compute_phase, make_agents_from_weights
from kindact_sim.confidence import cash_feedback, update_confidence
from kindact_sim.policies import _get_run_rng


def apply_demurrage(agents: list[Agent], rate: float) -> list[Agent]:
    """All balances, including exits and pending claims, decay exactly once."""
    updated = []
    for a in agents:
        wallet = copy.copy(a)
        wallet.balance *= 1 - rate
        updated.append(wallet)
    return updated


def _minted(flows):
    return fsum(flows.get(key, 0) for key in ('work_minting', 'fraud_minting', 'reserve_mint_cc'))


def _burned(s, flows):
    return fsum([s['supply'] * s['demurrage_rate'], flows.get('access_fee_burn', 0),
                 flows.get('transaction_fee_burn', 0), flows.get('hypercert_cc_burn', 0),
                 flows.get('redemptions', 0)])


def _stock(name, value):
    if not isfinite(value) or value < -1e-8:
        raise ArithmeticError(f"Invalid {name}: {value}")
    return name, max(0.0, value)  # tolerate roundoff on exact depletion


def update_supply(_params, substep, sH, s, _input, **kwargs):
    return _stock('supply', fsum([s['supply'], _minted(_input), -_burned(s, _input)]))


def update_reserve(_params, substep, sH, s, _input, **kwargs):
    # The daily quote changes after each payout. Never reprice all fills at
    # the month's initial quote. Single-price callers can omit the fiat field.
    out = _input.get('reserve_out_redemptions', _input.get('redemptions', 0) * s['exchange_rate'])
    return _stock('reserve_fiat', fsum([s['reserve_fiat'], _input.get('reserve_purchases', 0),
                                         _input.get('hypercert_fiat_sales', 0), -out]))


def update_exchange_rate(_params, substep, sH, s, _input, **kwargs):
    return 'exchange_rate', compute_exchange_rate(s['reserve_fiat'], s['supply'], s['r_target'])


def update_phase(_params, substep, sH, s, _input, **kwargs):
    return 'phase', compute_phase(s['supply'], s['reserve_fiat'], s['r_target'])


def update_total_minted(_params, substep, sH, s, _input, **kwargs):
    return 'total_minted', s['total_minted'] + _minted(_input)


def update_total_burned(_params, substep, sH, s, _input, **kwargs):
    return 'total_burned', s['total_burned'] + _burned(s, _input)


def update_total_issues(_params, substep, sH, s, _input, **kwargs):
    return ('total_issues_created', s['total_issues_created'] + _input.get('issues_created_count', 0))


def update_reward_multiplier(_params, substep, sH, s, _input, **kwargs):
    """Endogenous reward-maximization ratchet (tragedy of the commons).

    The multiplier drifts up by `reward_pressure` each month (the always-present
    incentive to raise rewards), counteracted by a brake proportional to the
    perceived dilution cost. Dilution is read off the freshly-updated exchange
    rate: a low rate (poor backing) signals the currency is being diluted. How
    much of that shared cost a community actually feels is set by
    `commons_internalization` (0 = free-rider/runaway inflation, 1 = fully
    self-restrained). The result is clamped to [1.0, reward_max_multiple].
    """
    pressure = _params.get('reward_pressure', 0.0)
    if pressure == 0.0:
        return ('reward_multiplier', s.get('reward_multiplier', 1.0))

    brake_strength = _params.get('reward_brake_strength', 1.0)
    internalization = _params.get('commons_internalization', 0.5)
    max_multiple = _params.get('reward_max_multiple', 10.0)

    # supply and reserve_fiat were updated in the first PSUB block, so this is
    # the current (post-mint/redeem) backing.
    rate = compute_exchange_rate(s['reserve_fiat'], s['supply'], s['r_target'])
    dilution_signal = min(1.0, max(0.0, 1.0 - rate))
    brake = internalization * brake_strength * dilution_signal

    m = s.get('reward_multiplier', 1.0)
    new_m = m * (1.0 + pressure - brake)
    new_m = min(max_multiple, max(1.0, new_m))
    return ('reward_multiplier', new_m)


def _update_participation(a, active_work, merchant_density, rate, trend, success):
    a.months_holding = a.months_holding + 1 if a.balance > 0 else 0
    a.confidence = update_confidence(a, trend, success, a.months_holding)
    a.is_panicking = a.confidence < a.panic_threshold
    a.acceptance_willingness = max(0.0, min(1.0,
        0.35 * a.intrinsic_motivation + 0.25 * min(1.0, rate * 2)
        + 0.20 * merchant_density + 0.20 * a.confidence
    ))
    activity_delta = (
        0.35 * (a.confidence - 0.5)
        + 0.25 * (0.3 if active_work else -0.1)
        + 0.25 * (a.intrinsic_motivation - 0.5)
        + 0.15 * (a.activity_level - 0.5)
    )
    a.activity_level = max(0.0, min(1.0, a.activity_level + activity_delta * 0.1))
    a.months_dormant = a.months_dormant + 1 if a.activity_level < 0.1 else 0
    a.exited = a.months_dormant >= 3


def _verify_wallets(agents, s):
    if any(not isfinite(a.balance) or a.balance < 0 for a in agents):
        raise ArithmeticError("Negative or non-finite CC balance")
    balance = fsum(a.balance for a in agents)
    net = s['total_minted'] - s['total_burned']
    for value in (balance, net):
        if not isclose(value, s['supply'], rel_tol=1e-11, abs_tol=1e-7):
            raise ArithmeticError(f"CC ledger mismatch: wallets={balance}, net={net}, supply={s['supply']}")


def update_agents(_params, substep, sH, s, _input, **kwargs):
    signals = s['_policy_signals']
    # The clearing policy already debited decay and locked claims. Use its
    # exact closing balances to preserve even small residual claims.
    closing = signals.get('closing_balances')
    if closing is None:
        agents = apply_demurrage(s['agents'], s['demurrage_rate'])
        updates = dict(signals.get('agent_updates', []))
        for a in agents:
            a.balance += updates.get(a.id, 0.0)
    else:
        agents = [copy.copy(a) for a in s['agents']]
        for a in agents:
            a.balance = closing[a.id]

    rate = compute_exchange_rate(s['reserve_fiat'], s['supply'], s['r_target'])
    old = s['exchange_rate']
    trend = (rate - old) / old if old > 0.001 else 0.0
    desired = signals.get('desired_redemptions', 0.0)
    actual = signals.get('redemptions', 0.0)
    success = actual / desired if desired > 0 else None
    average_price = signals.get('reserve_out_redemptions', 0.0) / actual if actual else 0.0

    active = [a for a in agents if not a.exited and a.activity_level >= 0.1]
    accepting = sum(a.agent_type == AgentType.MERCHANT and a.acceptance_willingness > 0.3
                    for a in active)
    density = accepting / len(active) if active else 0.0
    policy = _params.get('cashout_policy', 0)
    spent = {payer for payer, _, amount, _ in signals.get('transfers', ()) if amount > 0}
    for a in agents:
        if not a.first_work_month and a.id in signals.get('work_done', ()):
            a.first_work_month = s['timestep']  # Stage two already uses the closing month.
        if _params.get('behavioural_work'):
            # Past experience fades. Missed offers are not treated as rejection.
            a.experience *= .8
            if a.id in signals.get('work_done', ()):
                a.experience += .1 * (_params['volunteer_support'] - .5)
        earned = signals.get('earnings', {}).get(a.id, 0.0)
        redeemed = signals.get('redemption_fills', {}).get(a.id, 0.0)
        a.total_earned += earned
        a.total_redeemed += redeemed
        a.fiat_redeemed += redeemed * average_price
        a.fiat_spent += signals.get('purchases', {}).get(a.id, 0.0)
        if a.id in signals.get('shocked', ()):
            a.confidence *= 0.3
        if not a.exited:
            # Clearing is pro rata. Only requesters personally saw this fill.
            # A merchant purchase partly substitutes for cash that month.
            active_work = earned > 0 if not policy else a.id in signals.get('work_done', ())
            personal_trend, personal_success = trend, success
            if policy:
                claimant = a.id in signals.get('redemption_fills', {})
                personal_trend, personal_success = cash_feedback(
                    a, _params, trend, success, claimant=claimant, spent=a.id in spent)
            _update_participation(a, active_work, density, rate, personal_trend, personal_success)
        if a.exited or a.id in signals.get('leaving', ()):
            a.exited = True
            a.activity_level = 0.0
            a.is_panicking = False

    n_new = signals.get('new_agents_count', 0)
    if n_new:
        from kindact_sim.agent_config import DEFAULT_POPULATION_MIX
        config = _params.get('_agent_config')
        weights = config.get_inflow_weights(s['timestep']) if config else DEFAULT_POPULATION_MIX
        phase = compute_phase(s['supply'], s['reserve_fiat'], s['r_target'])
        alpha, beta = {Phase.BOOTSTRAP: (5, 2), Phase.GROWTH: (3, 3), Phase.MATURITY: (2, 4)}[phase]
        agents.extend(make_agents_from_weights(
            n_new, weights, _get_run_rng(_params, s), start_id=max((a.id for a in agents), default=-1) + 1,
            motivation_alpha=alpha, motivation_beta=beta))
    if closing is not None:
        _verify_wallets(agents, s)
    return 'agents', agents


def update_hypercerts(_params, substep, sH, s, _input, **kwargs):
    portfolio = list(s['hypercert_portfolio'])
    for idx, sale in _input.get('sold_hypercerts', {}).items():
        if portfolio[idx].sold or portfolio[idx].id != sale.id or not sale.sold:
            raise ValueError("Invalid Hypercert sale")
        portfolio[idx] = sale
    count = _input.get('issues_created_count', 0)
    workers = _input.get('verified_workers', [None] * count)
    if count != len(workers):
        raise ValueError("Each verified work item needs one credential")
    next_id = max((h.id for h in portfolio), default=-1) + 1
    for i, worker in enumerate(workers, start=next_id):
        # No booked asset value until a buyer pays. The credential ID also
        # identifies the simulated work item, independently of its reward.
        portfolio.append(Hypercert(id=i, work_id=i, implementer_id=worker,
                                   value_estimate=0.0, created_at=s['timestep'] + 1))
    return 'hypercert_portfolio', portfolio


def update_redemption_queue(_params, substep, sH, s, _input, **kwargs):
    return 'redemption_queue', s['_policy_signals']['redemption_queue']


def store_policy_signals(_params, substep, sH, s, _input, **kwargs):
    """Retain the fields needed by stage 2, without duplicating inventory."""
    keys = ('eligible_workers', 'raw_recipients', 'panicking', 'work_done', 'work_offered', 'raw_offers', 'feasible_offers',
            'closing_balances', 'desired_redemptions', 'redemptions', 'reserve_out_redemptions',
            'redemption_fills', 'earnings', 'purchases', 'shocked', 'leaving',
            'new_agents_count', 'redemption_queue', 'transfers', 'whale_id', 'whale_transfers')
    return '_policy_signals', {key: _input[key] for key in keys}


def update_timestep(_params, substep, sH, s, _input, **kwargs):
    # cadCAD advances its one-based clock between the two update blocks.
    t = s['timestep']
    cb = _params.get('_progress_cb')
    if cb is not None:
        cb(t, _params.get('_total_timesteps', t))
    return 'timestep', t


def _build_event_entry(_params, s, flows):
    """Record unrounded flows so the event log also serves as a ledger."""
    supply = update_supply(_params, 1, [], s, flows)[1]
    reserve = update_reserve(_params, 1, [], s, flows)[1]
    phase = compute_phase(supply, reserve, s['r_target'])
    members = [a for a in s['agents'] if not a.exited]
    panicking = flows['panicking']
    confidences = [a.confidence * (0.3 if a.id in flows['shocked'] else 1) for a in members]

    fields = ('work_minting', 'fraud_minting', 'reserve_mint_cc', 'demurrage_burn',
              'access_fee_burn', 'transaction_fee_burn', 'hypercert_cc_burn',
              'trade_volume_cc', 'trade_count', 'desired_redemptions', 'new_redemptions',
              'redemptions', 'redemption_days', 'floor_paused', 'queue_decay',
              'reserve_out_redemptions', 'hc_sold_count', 'hc_sold_total', 'hc_market_sales',
              'hc_community_sales', 'reserve_in_market', 'reserve_in_community',
              'whale_dump', 'whale_requested_cc', 'whale_redeemed_cc', 'confidence_shock',
              'exit_requests')
    entry = {k: flows[k] for k in fields}
    entry.update({
        'timestep': s['timestep'] + 1, 'event': 'step_summary', 'phase': phase.value,
        'n_agents': len(members), 'new_joined': flows['new_agents_count'],
        'n_dormant': sum(a.activity_level < 0.1 for a in members),
        'agent_types': dict(Counter(a.agent_type.value for a in members)),
        'avg_confidence': fsum(confidences) / len(members) if members else 0.0,
        'confidence_min': min(confidences, default=0.0),
        'confidence_max': max(confidences, default=0.0),
        'n_panicking': len(panicking),
        'panicking_by_type': dict(Counter(a.agent_type.value for a in members if a.id in panicking)),
        'supply_before': s['supply'], 'supply_after': supply,
        'reserve_before': s['reserve_fiat'], 'reserve_after': reserve,
        'reserve_delta': fsum([flows['reserve_purchases'], flows['hypercert_fiat_sales'],
                               -flows['reserve_out_redemptions']]),
        'reserve_in_purchases': flows['reserve_purchases'],
        'reserve_in_hypercerts': flows['hypercert_fiat_sales'],
        'unfulfilled_redemptions': fsum(e['amount'] for e in flows['redemption_queue']),
        'reward_multiplier': s.get('reward_multiplier', 1.0),
        'issues_created': flows['issues_created_count'],
        'hc_issued_count': flows['issues_created_count'],
        'effective_issue_rate': flows['_effective_issue_rate'],
    })

    notable = []
    if phase != s['phase']:
        notable.append(f"Phase transition {s['phase'].value} → {phase.value}")
    if entry['floor_paused']:
        notable.append("Cash-outs paused at the backing floor")
    if entry['confidence_shock']:
        notable.append("Confidence shock (bank run event)")
    if entry['whale_dump']:
        notable.append(f"Whale dump requested {entry['whale_requested_cc']:,.0f} CC")
    if entry['exit_requests']:
        notable.append(f"Exit wave of {entry['exit_requests']} members")
    if entry['unfulfilled_redemptions'] > 0:
        notable.append(f"{entry['unfulfilled_redemptions']:,.0f} CC awaiting redemption")
    if entry['fraud_minting'] > 0.1 * entry['work_minting']:
        notable.append(f"Significant fraud of {entry['fraud_minting']:,.0f} CC")
    if entry['hc_sold_count']:
        notable.append(f"{entry['hc_sold_count']} Hypercerts sold for "
                       f"${entry['reserve_in_hypercerts']:,.0f} and {entry['hypercert_cc_burn']:,.0f} CC")
    entry['notable_events'] = notable
    return entry


def update_events_log(_params, substep, sH, s, _input, **kwargs):
    return 'events_log', [_build_event_entry(_params, s, _input)]
