import pytest

from kindact_sim.scenarios import SCENARIOS, apply_events, ScenarioConfig
from kindact_sim.types import Phase


def test_bootstrap_scenario_exists():
    assert 'bootstrap' in SCENARIOS
    s = SCENARIOS['bootstrap']
    assert s.n_users == 50
    assert s.timesteps == 36


def test_bank_run_scenario_exists():
    assert 'bank_run' in SCENARIOS
    assert len(SCENARIOS['bank_run'].conditional_events) == 1


def test_all_scenarios_exist():
    assert 'hypercert_crash' in SCENARIOS
    assert 'fraud_wave' in SCENARIOS
    assert 'stagnation' in SCENARIOS
    assert 'whale_dump' in SCENARIOS
    assert 'demurrage_evasion' not in SCENARIOS
    assert 'exit_wave' in SCENARIOS


def test_apply_events_no_events():
    scenario = SCENARIOS['bootstrap']
    base_params = {
        'reward_per_issue': 50.0,
        'issues_per_user_month': 2.0,
        'verification_quality': 0.9,
        'growth_rate': 15,
        'hypercert_sale_prob': 0.1,
        'hypercert_avg_price': 1000.0,
    }
    modified = apply_events(scenario, base_params, timestep=0)
    assert modified['reward_per_issue'] == 50.0


def test_apply_events_bank_run_on_exchange_open():
    """Bank run fires as soon as exchange opens."""
    scenario = SCENARIOS['bank_run']
    base_params = {'reward_per_issue': 50.0, 'hypercert_sale_prob': 0.1}
    state = {'phase': Phase.GROWTH, 'supply': 200_000, 'reserve_fiat': 150_000}
    modified = apply_events(scenario, base_params, timestep=10, state=state)
    assert '_confidence_shock' in modified
    assert modified['_confidence_shock'] == 0.7


def test_apply_events_bank_run_fallback_at_20():
    """Bank run fires at month 20 even if exchange is still closed."""
    scenario = SCENARIOS['bank_run']
    base_params = {'reward_per_issue': 50.0, 'hypercert_sale_prob': 0.1}
    state = {'phase': Phase.BOOTSTRAP, 'reserve_fiat': 0}
    modified = apply_events(scenario, base_params, timestep=20, state=state)
    assert '_confidence_shock' in modified
    assert modified['_confidence_shock'] == 0.7


def test_apply_events_bank_run_fires_only_once():
    """Conditional event only fires once."""
    scenario = SCENARIOS['bank_run']
    base_params = {'reward_per_issue': 50.0, 'hypercert_sale_prob': 0.1}
    state = {'phase': Phase.GROWTH, 'supply': 200_000, 'reserve_fiat': 150_000}
    apply_events(scenario, base_params, timestep=10, state=state)
    # Second call should not re-apply
    modified2 = apply_events(scenario, base_params, timestep=11, state=state)
    assert '_confidence_shock' not in modified2


def test_apply_events_hypercert_crash():
    scenario = SCENARIOS['hypercert_crash']
    base_params = {'hypercert_sale_prob': 0.1}
    modified = apply_events(scenario, base_params, timestep=12)
    assert modified['hypercert_sale_prob'] == 0.01


def test_scenario_config_has_events():
    s = ScenarioConfig(
        name='test',
        n_users=50,
        timesteps=36,
        params={'reward_per_issue': 50.0},
        events={10: [{'type': 'hypercert_crash', 'duration': 6}]},
    )
    assert 10 in s.events


@pytest.mark.parametrize('name,key,start,end,expected', [
    ('compound', 'growth_rate', 3, 7, 45),
    ('compound', 'verification_quality', 8, 16, .4),
    ('fraud_wave', 'verification_quality', 8, 14, .5),
    ('hypercert_crash', 'hypercert_sale_prob', 12, 18, .01),
    ('hypercert_crash', 'community_buyer_multiplier', 12, 18, 0),
    ('stagnation', 'growth_rate', 15, 24, 0),
    ('stagnation', 'issues_per_user_month', 15, 24, .6),
])
def test_shock_is_active_for_the_whole_window(name, key, start, end, expected):
    sc = SCENARIOS[name]
    base = dict(sc.params)
    for month in range(1, 37):
        actual = apply_events(sc, base, month)[key]
        assert actual == pytest.approx(expected if start <= month < end else sc.params[key])
    assert base == sc.params


def test_inflation_compounds_then_resets():
    sc = SCENARIOS['cc_inflation']
    for month in range(1, 17):
        months = month - 2 if 3 <= month <= 14 else 0
        assert apply_events(sc, sc.params, month)['reward_per_issue'] == pytest.approx(50 * 1.1**months)
    pulse = ScenarioConfig('test', 1, 3, {}, {2: [{'type': 'inflation_spike'}]})
    assert apply_events(pulse, {}, 2)['reward_per_issue'] == 100
    assert apply_events(pulse, {}, 3) == {}


def test_conditional_requires_actual_exchange_and_is_scoped_to_draw():
    sc = SCENARIOS['bank_run']
    params = dict(sc.params)
    state = dict(phase=Phase.GROWTH, supply=200_000, reserve_fiat=9999)
    assert '_confidence_shock' not in apply_events(sc, params, 1, state)
    state['reserve_fiat'] = 10_000
    params['daily_redemption_cap'] = 0
    assert '_confidence_shock' not in apply_events(sc, params, 2, state)
    params['daily_redemption_cap'] = .01
    for run in (1, 2):
        state['run'] = run
        assert apply_events(sc, params, 3, state)['_confidence_shock'] == .7
        assert '_confidence_shock' not in apply_events(sc, params, 20, state)


def test_invalid_shocks_fail_loudly():
    sc = ScenarioConfig('test', 1, 3, {})
    for event in [dict(type='unknown'), dict(type='stagnation', duration=0)]:
        sc.events = {1: [event]}
        with pytest.raises(ValueError):
            apply_events(sc, {}, 1)
    sc.events = {}
    sc.conditional_events = [dict(type='bank_run', condition='unknown')]
    with pytest.raises(ValueError):
        apply_events(sc, {}, 1, {})
