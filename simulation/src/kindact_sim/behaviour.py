"""Illustrative work decisions. All inputs are known before monthly clearing."""
import numpy as np

from kindact_sim.state import exchange_open
from kindact_sim.types import AgentType


def opportunities(params, state, eligible, rate):
    """Separate streams prevent a change in acceptance from rerolling offers."""
    seed = [params.get('_base_seed', 42), state.get('run', 1), state['timestep'], 317]
    supply, fit, choice = (np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(3))
    people = [a for a in eligible if a.agent_type in (AgentType.CONTRIBUTOR, AgentType.PANICKER)]
    capacity = sum(a.activity_level * a.acceptance_willingness for a in eligible
                   if a.agent_type == AgentType.MERCHANT)
    spend = min(1., capacity / max(1, len(people))) * params['merchant_access']
    cash = 0.
    if params.get('cashout_policy') != 1 and exchange_open(
            state['supply'], state['reserve_fiat'], params['reserve_floor']):
        # Discount the quote for limited throughput and already queued demand.
        fraction = 1 - (1 - params['daily_redemption_cap']) ** params['days_per_month']
        cap = min(state['supply'], state['reserve_fiat'] * fraction / state['exchange_rate'])
        queued = sum(e['amount'] for e in state['redemption_queue'])
        cash = min(1., state['exchange_rate']) * cap / (state['supply'] + queued)
    # More cash-reliant people place less value on a merchant-only market.
    usable = {}
    for person in people:
        if params.get('cashout_policy', 0) == 0:
            usable[person.id] = spend + (1 - spend) * cash
        else:
            reliance = person.cash_preference * params['cashout_reliance']
            local = spend * (1 - reliance)
            usable[person.id] = local + (1 - local) * cash * reliance
    offers = supply.poisson([rate * a.activity_level for a in people])
    feasible = fit.binomial(offers, params['task_fit'])
    raw = dict(zip((a.id for a in people), map(int, offers)))
    return dict(zip(raw, map(int, feasible))), raw, usable, choice


def probability(agent, reward, usable, reference, *, crowd_share=0., neutral_share=0., crowd_strength=0.):
    # Intrinsic work can continue without a market. The financial component
    # saturates at large rewards and vanishes when neither route is available.
    intrinsic = min(1., max(0., agent.intrinsic_motivation + agent.experience))
    if crowd_share <= agent.response_rank < crowd_share + neutral_share:
        return intrinsic
    value = reward * usable
    incentive = value / (reference * agent.reward_scale + value)
    if agent.response_rank < crowd_share and reward > 0:
        # A token payment may reframe volunteering as poorly paid work.
        # The assumed penalty tapers off as the reward becomes useful.
        intrinsic *= 1 - crowd_strength * (1 - incentive)
    return intrinsic + (1 - intrinsic) * agent.confidence * incentive


def retention(wallets, month, offers, completed, *, signals=None):
    """One observation per first worker, including later exits and dormant wallets."""
    cohort = {a.id for a in wallets if a.first_work_month == month - 1 and month > 1}
    reached = cohort.intersection(offers)
    returned = reached.intersection(completed)
    counts = dict(first_workers=sum(a.first_work_month == month for a in wallets),
                  follow_up=len(cohort), no_offer=len(cohort - reached),
                  offered=len(reached), declined=len(reached - returned), returned=len(returned))
    if signals is not None:
        # Use opening eligibility. The closing wallet may have changed state.
        missing = cohort - reached
        for reason, ids in (
            ('left', signals['leaving']),
            ('panic', signals['panicking']),
            ('whale', {signals['whale_id']}),
            ('unsuitable', signals['raw_recipients']),
            ('no_task', signals['eligible_workers']),
        ):
            counts['missed_' + reason] = len(missing.intersection(ids))
            missing.difference_update(ids)
        counts['missed_inactive'] = len(missing)
    return counts
