from kindact_sim.types import Agent, AgentType


def cash_feedback(agent, params, trend, success, *, claimant, spent):
    """Scale cash signals without changing the amount owed or paid."""
    policy = params['cashout_policy']
    if policy == 1:
        return 0., None
    reliance = agent.cash_preference * params['cashout_reliance']
    if spent:
        reliance *= .5
    trend *= reliance
    if success is None:
        return trend, None
    exposure = reliance * (1. if claimant else params['cashout_hearsay'])
    # An announced limit dampens shortfall news. A promise creates an
    # expectation of full payment, so even a partial fill can disappoint.
    if policy == 2:
        signal = success - .5
        if signal < 0:
            signal *= .25
    else:
        signal = (success - 1.) * .5
    return trend, .5 + signal * exposure


def update_confidence(
    agent: Agent,
    exchange_rate_trend: float,
    redemption_success_rate: float | None,
    months_holding: int,
) -> float:
    w_trend = 0.3
    w_redemption = 0.4
    w_holding = 0.1
    w_inertia = 0.2

    # 1. Trend signal: uses relative (%) change, ±50% saturates
    trend_signal = max(-1.0, min(1.0, exchange_rate_trend * 2))

    # 2. No demand conveys no information. For actual claims use the
    # fulfilled share, with 50% neutral and a near-total shortfall negative.
    redemption_signal = (0.0 if redemption_success_rate is None
                         else max(-1.0, min(1.0, 2 * redemption_success_rate - 1)))

    # 3. Holding signal: familiarity grows over time, never penalizes.
    #    Panickers gain less comfort from holding — they remain anxious.
    holding_progress = min(1.0, months_holding / 12.0)
    if agent.agent_type == AgentType.PANICKER:
        holding_signal = holding_progress * 0.3
    else:
        holding_signal = holding_progress

    # 4. Inertia: mild mean-reversion toward a baseline.
    #    Panickers revert toward a lower baseline (naturally anxious).
    if agent.agent_type == AgentType.PANICKER:
        baseline = 0.25
    else:
        baseline = 0.5
    inertia_signal = (baseline - agent.confidence) * 2

    delta = (
        w_trend * trend_signal
        + w_redemption * redemption_signal
        + w_holding * holding_signal
        + w_inertia * inertia_signal
    )

    new_confidence = agent.confidence + delta * 0.15
    return max(0.0, min(1.0, new_confidence))
