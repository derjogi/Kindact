from math import isfinite
from numbers import Real

import numpy as np
from cadCAD.configuration import Experiment
from cadCAD.configuration.utils import config_sim

from kindact_sim.state import build_genesis_state, compute_exchange_rate, compute_phase
from kindact_sim.policies import agent_decisions
from kindact_sim.mechanisms import (
    update_supply, update_reserve, update_exchange_rate,
    update_phase, update_total_minted, update_total_burned,
    update_total_issues, update_reward_multiplier,
    update_agents, update_hypercerts, update_redemption_queue,
    update_timestep, update_events_log, store_policy_signals,
)
from kindact_sim.scenarios import SCENARIOS, _DEFAULT_PARAMS
from kindact_sim.agent_config import AgentConfig


def _validate(params):
    fractions = {'cashout_hearsay', 'cashout_reliance',
                 'crowd_share', 'neutral_share', 'crowd_strength', 'volunteer_support',
                 'task_fit', 'merchant_access', 'worker_cashout', 'demurrage_rate', 'verification_quality', 'access_fee_fraction',
                 'commons_internalization', 'daily_redemption_cap', 'transaction_fee_rate',
                 'reserve_floor', 'hypercert_cc_fraction'}
    for key, value in params.items():
        if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value) or value < 0:
            raise ValueError(f"{key} must be a finite non-negative number")
        if key in fractions and value > 1:
            raise ValueError(f"{key} must be between zero and one")
    if type(params['cashout_policy']) is not int or params['cashout_policy'] not in range(4):
        raise ValueError("Choose cash-out policy 0, 1, 2 or 3")
    if params['crowd_share'] + params['neutral_share'] > 1:
        raise ValueError("Discouraged and neutral shares must sum to at most one")
    if params['behavioural_work'] not in (0, 1) or params['reward_reference'] <= 0:
        raise ValueError("Choose work model 0 or 1 and a positive reward reference")
    if params['hypercert_min_price'] > params['hypercert_max_price']:
        raise ValueError("Hypercert starting price exceeds mature price")
    if params['reward_max_multiple'] < 1 or params['r_target'] <= 0 or params['issues_per_user_target'] <= 0:
        raise ValueError("Use positive targets and a reward cap of at least one")
    if type(params['days_per_month']) is not int or params['days_per_month'] < 1:
        raise ValueError("days_per_month must be a positive integer")
    if type(params['hypercert_no_sale_months']) is not int:
        raise ValueError("hypercert_no_sale_months must be an integer")


def initial_state(n_users, mix, params, seed):
    state = build_genesis_state(n_users=n_users, seed=seed, population_mix=mix,
                                r_target=params['r_target'])
    supply, reserve = params['initial_supply'], params['initial_reserve']
    if supply and not n_users:
        raise ValueError("Opening supply requires at least one wallet")
    for agent in state['agents']:
        agent.balance = supply / n_users
    state.update(demurrage_rate=params['demurrage_rate'], supply=supply,
                 total_minted=supply, reserve_fiat=reserve,
                 phase=compute_phase(supply, reserve, state['r_target']),
                 exchange_rate=compute_exchange_rate(reserve, supply, state['r_target']))
    return state


def build_experiment(scenario_name: str, n_runs: int = 1, seed: int = 42,
                     agent_config: AgentConfig | None = None,
                     timesteps: int | None = None, progress_cb=None, *,
                     param_overrides: dict | None = None) -> Experiment:
    agent_config = agent_config or AgentConfig()
    scenario = SCENARIOS[scenario_name]
    scenario_timesteps = scenario.timesteps if timesteps is None else timesteps
    for name, value, minimum in [('n_runs', n_runs, 1), ('timesteps', scenario_timesteps, 1),
                                 ('seed', seed, 0), ('n_users', scenario.n_users, 0)]:
        if type(value) is not int or value < minimum:
            raise ValueError(f"{name} must be an integer >= {minimum}")
    changes = dict(param_overrides or {})
    unknown = changes.keys() - _DEFAULT_PARAMS.keys()
    if unknown:
        raise ValueError(f"Unknown parameter override(s): {sorted(unknown)}")
    params = _DEFAULT_PARAMS | scenario.params | changes
    if agent_config.disable_purchases:
        params.update(hypercert_sale_prob=0., community_buyer_multiplier=0.,
                      speculation_intensity=0.)
    _validate(params)
    genesis = initial_state(scenario.n_users, agent_config.population_mix, params, seed)
    params['_scenario'] = scenario
    params['_base_seed'] = seed
    params['_scenario_name'] = scenario_name
    params['_agent_config'] = agent_config
    params['_total_timesteps'] = scenario_timesteps

    partial_state_update_blocks = [
        {
            'policies': {
                'agent_decisions': agent_decisions,
            },
            'variables': {
                'supply': update_supply,
                'reserve_fiat': update_reserve,
                'total_minted': update_total_minted,
                'total_burned': update_total_burned,
                'total_issues_created': update_total_issues,
                'hypercert_portfolio': update_hypercerts,
                'events_log': update_events_log,
                '_policy_signals': store_policy_signals,
            },
        },
        {
            'policies': {},
            'variables': {
                'exchange_rate': update_exchange_rate,
                'phase': update_phase,
                'reward_multiplier': update_reward_multiplier,
                'agents': update_agents,
                'redemption_queue': update_redemption_queue,
                'timestep': update_timestep,
            },
        },
    ]

    sim_config = config_sim({
        'N': n_runs,
        'T': range(scenario_timesteps),
        'M': params,
    })

    exp = Experiment()
    exp.append_model(
        model_id=scenario_name,
        initial_state=genesis,
        partial_state_update_blocks=partial_state_update_blocks,
        sim_configs=sim_config,
    )
    for index, config in enumerate(exp.configs):
        # Each draw has its own initial traits and policy stream. Keep callbacks
        # out of cadCAD's deep copies (Streamlit UI objects cannot be pickled).
        if index:
            config.initial_state = initial_state(scenario.n_users, agent_config.population_mix,
                                                 params, np.random.SeedSequence([seed, index, 1]))
        config.sim_config['M'] = dict(config.sim_config['M'], _progress_cb=progress_cb)
    return exp
