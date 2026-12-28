from dataclasses import dataclass, field
from typing import Any

from kindact_sim.state import exchange_open


@dataclass
class ScenarioConfig:
    name: str
    n_users: int
    timesteps: int
    params: dict[str, Any]
    events: dict[int, list[dict]] = field(default_factory=dict)
    conditional_events: list[dict] = field(default_factory=list)
    description: str = ""


def _check_condition(condition: str, state: dict, params: dict) -> bool:
    if condition != 'exchange_open':
        raise ValueError(f'Unknown event condition {condition!r}')
    return (params.get('cashout_policy') != 1 and params.get('daily_redemption_cap', .01) > 0
            and exchange_open(state.get('supply', 0), state.get('reserve_fiat', 0),
                              params.get('reserve_floor', .05)))


# End markers are exclusive. Resolve the schedule from the base on every call
# so direct probes and sequential execution see exactly the same active shocks.
_ENDS = {
    'hypercert_recovery': 'hypercert_crash',
    'fraud_wave_end': 'fraud_wave',
    'growth_spike_end': 'growth_spike',
    'stagnation_end': 'stagnation',
    'compounding_inflation_end': 'compounding_inflation',
}
_PERSISTENT = set(_ENDS.values()) - {'compounding_inflation'}


def _scheduled_events(scenario, month):
    active = {}
    pulses = []
    for start in sorted(scenario.events):
        if start > month:
            break
        for event in scenario.events[start]:
            kind = event['type']
            if kind in _ENDS:
                active.pop(_ENDS[kind], None)
            elif kind in _PERSISTENT or 'duration' in event:
                if 'duration' in event and event['duration'] < 1:
                    raise ValueError('Event duration must be positive')
                active.pop(kind, None)
                if 'duration' not in event or month < start + event['duration']:
                    active[kind] = event
            elif start == month:
                pulses.append(event)
    return [*active.values(), *pulses]


def apply_events(scenario: ScenarioConfig, base_params: dict, timestep: int,
                 state: dict | None = None) -> dict:
    """Apply one-based month overrides. Only conditional triggers keep run-local state."""
    params = dict(base_params)
    all_events = _scheduled_events(scenario, timestep)
    if state is not None:
        for index, event in enumerate(scenario.conditional_events):
            fired_key = f"_fired_{state.get('run', 1)}_{index}"
            if event['type'] == 'bank_run' and params.get('cashout_policy') == 1:
                continue  # No withdrawal market exists to trigger a run.
            if base_params.get(fired_key):
                continue
            condition = event.get('condition')
            fallback = event.get('fallback_timestep')
            if ((condition and _check_condition(condition, state, params)) or
                    (fallback is not None and timestep >= fallback)):
                all_events.append(event)
                base_params[fired_key] = True

    for event in all_events:
        kind = event['type']
        if kind == 'hypercert_crash':
            # A zero-demand run must stay at zero even during a crash.
            params['hypercert_sale_prob'] = min(
                base_params.get('hypercert_sale_prob', 0.1), event.get('demand', .01))
            params['community_buyer_multiplier'] = 0.0
        elif kind == 'bank_run':
            params['_confidence_shock'] = event.get('shock_pct', .4)
        elif kind == 'whale_dump':
            params['_whale_dump'] = {'pct_supply': event.get('pct_supply', .15)}
        elif kind == 'exit_wave':
            params['_exit_fraction'] = event.get('fraction', .2)
        elif kind == 'fraud_wave':
            params['verification_quality'] = event.get('quality', .5)
        elif kind == 'growth_spike':
            params['growth_rate'] = base_params.get('growth_rate', 15) * event.get('multiplier', 3)
        elif kind == 'stagnation':
            params['growth_rate'] = 0
            params['issues_per_user_month'] = base_params.get('issues_per_user_month', 2.) * .3
        elif kind in ('inflation_spike', 'compounding_inflation'):
            factor = 2 if kind == 'inflation_spike' else (
                1 + event.get('monthly_rate', .1)) ** event.get('months_elapsed', 1)
            params['reward_per_issue'] = base_params.get('reward_per_issue', 50.) * factor
        else:
            raise ValueError(f'Unknown scenario event {kind!r}')
    return params


def _make_inflation_events(
    start: int, duration_months: int, monthly_rate: float = 0.10
) -> dict[int, list[dict]]:
    """Generate per-month compounding inflation events."""
    events: dict[int, list[dict]] = {}
    for m in range(duration_months):
        events[start + m] = [
            {
                "type": "compounding_inflation",
                "monthly_rate": monthly_rate,
                "months_elapsed": m + 1,
            }
        ]
    events[start + duration_months] = [{"type": "compounding_inflation_end"}]
    return events


# Policy 0 is retained for exact replay of previous snapshots.
CASH_DEFAULTS = dict(cashout_policy=2, cashout_hearsay=.15, cashout_reliance=1.)
WORK_DEFAULTS = dict(**CASH_DEFAULTS, behavioural_work=1, task_fit=.8, reward_reference=50., merchant_access=1.,
                     worker_cashout=.05, crowd_share=.25, neutral_share=.25,
                     crowd_strength=.25, volunteer_support=.5)

_DEFAULT_PARAMS = {
    **WORK_DEFAULTS,
    'initial_supply': 0.0,
    'initial_reserve': 0.0,
    'demurrage_rate': .01,
    'r_target': 1_000_000.,
    'reserve_floor': .05,
    'daily_redemption_cap': .01,
    'days_per_month': 30,
    'buy_premium': .03,
    'community_buyer_multiplier': 1.,
    'hypercert_budget': 25_000.,
    'transaction_fee_rate': 0.,
    'hypercert_cc_fraction': 0.,
    'speculator_budget': 1_000.,
    'risk_free_rate': .0033,
    'reward_per_issue': 50.0,
    'issues_per_user_target': 5.,
    'issues_per_user_month': 2.0,
    'verification_quality': 0.9,
    'growth_rate': 15,
    'hypercert_sale_prob': 3.0,
    'hypercert_min_price': 100.0,
    'hypercert_max_price': 2000.0,
    'hypercert_no_sale_months': 5,
    'access_fee_fraction': 0.05,
    'access_fee_amount': 10.0,
    # Speculation: multiplier on speculator buy size. <1.0 dampens speculative
    # CC creation (demurrage + redemption cap already make holding $CC costly,
    # so a well-designed demurrage currency attracts modest speculation).
    'speculation_intensity': 0.4,
    # Endogenous reward-maximization ratchet (tragedy of the commons). Each
    # community privately benefits from raising reward_per_issue, while the
    # dilution cost (falling backing/exchange rate) is shared. The effective
    # reward is reward_per_issue * reward_multiplier, where the multiplier
    # drifts up by `reward_pressure` each month, braked by the perceived
    # dilution cost scaled by `commons_internalization`. Off by default
    # (pressure=0 -> multiplier stays 1.0).
    'reward_pressure': 0.0,            # baseline monthly upward drift (e.g. 0.02 = +2%/mo)
    'reward_brake_strength': 1.0,      # how strongly perceived dilution counters pressure
    'commons_internalization': 0.5,   # [0,1]: 0 = free-rider/runaway, 1 = fully self-restrained
    'reward_max_multiple': 10.0,       # clamp to avoid numeric explosion
}

# Stress cases start from existing, equally distributed holdings. The control
# shares their opening balance sheet. Bootstrap itself still starts with zero.
_FUNDED = dict(initial_supply=250_000., initial_reserve=50_000.)
_NO_SALES = dict(hypercert_sale_prob=0., community_buyer_multiplier=0.)


def _preset(name, description, *, events=None, triggers=None, **settings):
    return ScenarioConfig(name, 50, 36, _DEFAULT_PARAMS | settings,
                          events or {}, triggers or [], description)


_PRESETS = [
    _preset('bootstrap', 'Cold start with organic growth and no shocks.'),
    _preset('funded_reference', 'Control with 250,000 CC and $50,000 already outstanding.', **_FUNDED),
    _preset('bank_run', 'Funded run. Shock 70% at first open month or month 20 if still closed.',
            triggers=[dict(type='bank_run', shock_pct=.7, condition='exchange_open', fallback_timestep=20)],
            **_FUNDED),
    _preset('hypercert_crash', 'Claim demand crashes in months 12–17 and recovers in month 18.',
            events={12: [dict(type='hypercert_crash')], 18: [dict(type='hypercert_recovery')]},
            **_FUNDED),
    _preset('fraud_wave', 'Verification quality drops in months 8–13 and recovers in month 14.',
            events={8: [dict(type='fraud_wave', quality=.5)], 14: [dict(type='fraud_wave_end')]}),
    _preset('stagnation', 'Growth stops and activity falls in months 15–23.',
            events={15: [dict(type='stagnation')], 24: [dict(type='stagnation_end')]}),
    _preset('whale_dump', 'A concentrated 15% cash-out request from existing wallets in month 16.',
            events={16: [dict(type='whale_dump', pct_supply=.15)]}, **_FUNDED),
    _preset('exit_wave', '20% of participants attempt to exit in month 10. All balances still decay.',
            events={10: [dict(type='exit_wave', fraction=.2)]}, **_FUNDED),
    _preset('cc_inflation', 'Rewards grow 10% per month in months 3–14, then reset.',
            events=_make_inflation_events(start=3, duration_months=12, monthly_rate=.10)),
    _preset('no_buyers', 'No fiat claim buyers or speculative purchases. Ordinary withdrawals.',
            **_FUNDED, **_NO_SALES, speculation_intensity=0.),
    _preset('buyer_exit', 'External and community fiat claim buyers leave in month 13.',
            events={13: [dict(type='hypercert_crash', demand=0.)]}, **_FUNDED),
    _preset('below_floor', 'Opening backing is $0.04 per CC. Test pending requests and recovery.',
            initial_supply=250_000., initial_reserve=10_000.),
    _preset('near_gate', 'A month-one rush near the 100,000 CC scale threshold.',
            events={1: [dict(type='bank_run', shock_pct=.9)]},
            initial_supply=111_000., initial_reserve=25_000.),
    _preset('maturity_run', 'A 90% shock at the $1M target with 1.5M CC outstanding.',
            events={1: [dict(type='bank_run', shock_pct=.9)]},
            initial_supply=1_500_000., initial_reserve=1_000_000.),
    _preset('compound', 'Growth surge, verification failures, loss of buyers and a cash call.',
            events={3: [dict(type='growth_spike', duration=4)],
                    8: [dict(type='fraud_wave', quality=.4, duration=8)],
                    12: [dict(type='hypercert_crash', demand=0.)],
                    13: [dict(type='bank_run', shock_pct=.75)]}, **_FUNDED),
]
SCENARIOS = {scenario.name: scenario for scenario in _PRESETS}
