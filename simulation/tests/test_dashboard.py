"""Drive the actual Streamlit app, keeping presets and results in temporary directories."""
from pathlib import Path
import shutil

import pytest
from streamlit.testing.v1 import AppTest

from kindact_sim import agent_config, results


@pytest.fixture
def app(tmp_path, monkeypatch):
    folder = tmp_path / 'configs'
    folder.mkdir()
    for name in ('69NoPurchases.json', 'default.json'):
        shutil.copyfile(agent_config.CONFIGS_DIR / name, folder / name)
    monkeypatch.setattr(agent_config, 'CONFIGS_DIR', folder)
    monkeypatch.setattr(results, 'RESULTS', tmp_path / 'results')
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py'), default_timeout=30).run()
    assert not at.exception
    return at


def button(app, label):
    return next(b for b in app.button if b.label == label)


def click(app, label):
    button(app, label).click().run()
    assert not app.exception


def test_preset_switches_remove_stale_flux_and_handle_duplicate_months(app):
    app.selectbox(key='population_preset').select('69NoPurchases.json').run()
    assert app.checkbox(key='disable_purchases').value
    assert app.session_state['flux_count'] == 2
    app.button(key='remove_0').click().run()
    assert app.number_input(key='flux_month_0').value == 18
    click(app, 'Add inflow entry')
    app.number_input(key='flux_month_1').set_value(18).run()
    assert button(app, 'Run simulation').disabled
    app.selectbox(key='population_preset').select('default.json').run()
    assert not app.checkbox(key='disable_purchases').value
    assert app.session_state['flux_count'] == 0
    assert not button(app, 'Run simulation').disabled
    click(app, 'Save current config')
    assert 'my_config.json' in agent_config.AgentConfig.list_saved()
    click(app, 'Save current config')
    assert app.warning


def test_draws_stale_controls_and_save_restore(app):
    app.selectbox(key='scenario').select('bank_run')
    app.slider(key='months').set_value(4)
    app.slider(key='n_runs').set_value(2)
    app.run()
    assert app.number_input(key='param_initial_supply').value == 250_000
    app.number_input(key='param_hypercert_min_price').set_value(85.).run()
    click(app, 'Run simulation')
    assert not app.error
    assert len(app.metric) == 3
    assert not app.warning
    assert len(app.session_state['result']['df']) == 8
    next(s for s in app.selectbox if s.label == 'Draw').select(2).run()
    assert len(app.get('download_button')) == 1
    app.selectbox(key='scenario').select('bootstrap')
    app.selectbox(key='population_preset').select('69NoPurchases.json')
    app.run()
    assert any('Controls have changed' in w.value for w in app.warning)
    click(app, 'Save current results')
    assert not app.error
    path, = list(results.RESULTS.glob('*.json.gz'))
    saved = results.load_result(path)
    assert saved['params']['scenario_name'] == 'bank_run'
    assert saved['params']['param_overrides']['hypercert_min_price'] == 85.
    assert not saved['agent_config']['disable_purchases']
    click(app, 'Load saved result')
    assert not app.error
    assert app.selectbox(key='scenario').value == 'bank_run'
    assert app.number_input(key='param_hypercert_min_price').value == 85.
    assert app.session_state['flux_count'] == 0
    assert not app.warning


def test_one_month_validation_reset_and_no_sales(app):
    app.slider(key='months').set_value(1)
    app.number_input(key='param_hypercert_min_price').set_value(3000.)
    click(app, 'Run simulation')
    assert 'starting price' in app.error[0].value
    assert not app.metric
    click(app, 'Reset economic parameters')
    click(app, 'Run simulation')
    assert not app.error
    assert app.metric[0].value == '0 / 1'
    assert any('No withdrawal' in i.value for i in app.info)
    assert any('No cash received' in i.value for i in app.info)


def test_bad_files_and_empty_mix_are_recoverable(app):
    (agent_config.CONFIGS_DIR / 'broken.json').write_text('{} invalid')
    app.run()
    app.selectbox(key='population_preset').select('broken.json').run()
    assert app.error and not app.exception
    for name in agent_config.DEFAULT_POPULATION_MIX:
        app.slider(key='pop_'+name).set_value(0.)
    app.run()
    assert app.error and button(app, 'Run simulation').disabled
    app.selectbox(key='population_preset').select('default.json').run()
    assert not app.error
    results.RESULTS.mkdir()
    (results.RESULTS / 'old.pkl').write_bytes(b'legacy placeholder')
    (results.RESULTS / 'damaged.json.gz').write_bytes(b'invalid')
    app.run()
    click(app, 'Load saved result')
    assert 'Cannot load' in app.error[0].value
    assert any('Legacy' in c.value for c in app.caption)


def test_no_purchase_preset_roundtrips_with_schedule(app):
    app.slider(key='months').set_value(6)
    app.selectbox(key='population_preset').select('69NoPurchases.json')
    click(app, 'Run simulation')
    click(app, 'Save current results')
    app.selectbox(key='population_preset').select('default.json').run()
    click(app, 'Load saved result')
    assert not app.error and not app.warning
    assert app.checkbox(key='disable_purchases').value
    assert app.session_state['flux_count'] == 2
    assert app.number_input(key='flux_month_1').value == 18


def test_reject_incomplete_or_incompatible_results(tmp_path):
    import gzip
    import json
    from kindact_sim.run import run_simulation
    from kindact_sim.scenarios import SCENARIOS

    params = dict(scenario_name='bootstrap', n_runs=1, timesteps=2, seed=10,
                  param_overrides=dict(SCENARIOS['bootstrap'].params))
    frame = run_simulation(**params, compact=True)
    data = results.snapshot(frame, params, agent_config.AgentConfig())
    with pytest.raises(ValueError):
        results.save_result(tmp_path, ' ', data)
    file = results.save_result(tmp_path, 'records', data)
    with pytest.raises(FileExistsError):
        results.save_result(tmp_path, 'records', data)
    assert results.load_result(file)['df'].iloc[-1].events_log == frame.iloc[-1].events_log
    original = gzip.decompress(file.read_bytes())
    for change in (
        lambda r: r.update(version=2),
        lambda r: r['params'].update(scenario_name='gone'),
        lambda r: r['params']['param_overrides'].update(growth_rate=300),
        lambda r: r['df'][1].update(timestep=1),
        lambda r: r['df'][1]['events_log'].pop(),
    ):
        result = json.loads(original)
        change(result)
        file.write_bytes(gzip.compress(json.dumps(result).encode()))
        with pytest.raises(ValueError):
            results.load_result(file)


def test_bad_names_and_long_progress(app):
    app.selectbox(key='population_preset').select('default.json').run()
    app.selectbox(key='population_preset').select('(custom)').run()
    next(t for t in app.text_input if t.label == 'Config name').set_value('../invalid')
    click(app, 'Save current config')
    assert app.error
    app.slider(key='months').set_value(40)
    app.slider(key='n_runs').set_value(10)
    app.number_input(key='param_growth_rate').set_value(0)
    app.number_input(key='param_hypercert_sale_prob').set_value(30.)
    click(app, 'Run simulation')
    assert not app.error
    assert not any('No cash received' in item.value for item in app.info)
    next(t for t in app.text_input if t.label == 'Result name').set_value('../invalid')
    click(app, 'Save current results')
    assert app.error


def test_workspace_round_trip_keeps_economy_controls(app):
    app.number_input(key='param_cashout_policy').set_value(3).run()
    app.number_input(key='param_reward_per_issue').set_value(75.).run()
    app.radio[0].set_value('Community comparisons').run()
    assert not app.exception
    app.radio[0].set_value('Economy').run()
    assert not app.exception
    assert app.number_input(key='param_cashout_policy').value == 3
    assert app.number_input(key='param_reward_per_issue').value == 75
