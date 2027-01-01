"""Exercise the actual workspace selector, comparison form and downloads."""
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
from streamlit.testing.v1 import AppTest

from kindact_sim.community_ui import _export


def dashboard():
    path = Path(__file__).resolve().parents[1] / "app.py"
    ui = AppTest.from_file(str(path), default_timeout=60).run()
    ui.radio[0].set_value('Community comparisons').run()
    assert not ui.exception
    for field, value in [('months', 4), ('population', 50), ('draws', 2)]:
        ui.number_input(key='cc_' + field).set_value(value)
    return ui


def submit(ui, label):
    next(b for b in ui.button if b.label == label).click().run()
    assert not ui.exception


def test_comparison_download_and_invalid_shock():
    ui = dashboard()
    submit(ui, 'Compare communities')
    assert not ui.error
    config, draws, months, summary, variants = ui.session_state['community_result']
    assert len(months) == 24 and len(summary) == 6 and variants is None
    assert len(ui.metric) == 4 and len(ui.get('download_button')) == 1
    with ZipFile(BytesIO(_export(config, draws, months, summary, variants))) as bundle:
        assert json.loads(bundle.read('settings.json'))['settings']['population'] == 50
        assert len(pd.read_csv(bundle.open('monthly.csv'))) == 24
        assert len(pd.read_csv(bundle.open('summary.csv'))) == 6
    ui.selectbox(key='cc_shock').select('disaster')
    ui.number_input(key='cc_shock_month').set_value(5)
    submit(ui, 'Compare communities')
    assert ui.error and ui.warning
    assert ui.session_state['community_result'][0] == config


def test_sensitivity_export():
    ui = dashboard()
    ui.number_input(key='cc_draws').set_value(1)
    submit(ui, 'Compare and test sensitivity')
    assert not ui.error
    result = ui.session_state['community_result']
    with ZipFile(BytesIO(_export(*result))) as bundle:
        variants = pd.read_csv(bundle.open('sensitivity.csv'))
        assert variants.variant.nunique() > 1


def test_access_controls_reach_ledgers_and_download():
    ui = dashboard()
    for key, value in [('months', 18), ('draws', 1), ('renewal_rate', 1.),
                       ('sale_probability', 1.), ('initial_adoption', 1.), ('provider_share', .25)]:
        ui.number_input(key='cc_' + key).set_value(value)
    ui.selectbox(key='cc_renewal_mode').select('loyal')
    ui.selectbox(key='cc_renewal_budget').select('additional')
    ui.checkbox(key='cc_replenish_reserve').check()
    submit(ui, 'Compare communities')
    result = ui.session_state['community_result']
    with ZipFile(BytesIO(_export(*result))) as bundle:
        config = json.loads(bundle.read('settings.json'))['settings']
        assert config['renewal_mode'] == 'loyal' and config['renewal_budget'] == 'additional'
        assert config['replenish_reserve']
        months = pd.read_csv(bundle.open('monthly.csv'))
        assert months.renewal_attempts.sum() > 0 and months.provider_usd.sum() > 0
        summary = pd.read_csv(bundle.open('summary.csv'))
        assert summary.daily_availability_ratio.between(0, 1).all()
        assert 'sustainable_daily' in summary


def test_no_cash_out_shows_partner_costs():
    ui = dashboard()
    ui.selectbox(key='cc_redemption').select('never')
    submit(ui, 'Compare communities')
    assert any('What monthly funding' in panel.label for panel in ui.expander)
    assert ui.session_state['community_result'][2].open_days.sum() == 0
