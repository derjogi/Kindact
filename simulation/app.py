"""Streamlit controls for the same cadCAD runner used by the Python API."""
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from kindact_sim.agent_config import AgentConfig, DEFAULT_POPULATION_MIX
from kindact_sim.results import RESULTS, load_result, save_result, snapshot
from kindact_sim.run import run_simulation
from kindact_sim.scenarios import SCENARIOS

st.set_page_config(page_title="Kindact Economy Simulator", layout="wide")
if st.sidebar.radio("Workspace", ["Economy", "Community comparisons"]) == "Community comparisons":
    from kindact_sim.community_ui import render

    # Streamlit discards widget keys that are absent on the next page.
    # Preserve the economy settings used to compare against the saved draw.
    for key in list(st.session_state):
        if (key.startswith(('param_', 'pop_', 'flux_')) or
                key in {'population_preset', 'disable_purchases', 'scenario', 'n_runs', 'seed', 'months'}):
            st.session_state[key] = st.session_state[key]
    render()
    st.stop()

st.title("Kindact Economy Simulator")
st.caption("Synthetic behaviour and prices. Compare assumptions against a control before interpreting a shock.")
ss = st.session_state


def set_population(config):
    for key in list(ss):
        if key.startswith(('pop_', 'flux_')):
            del ss[key]
    ss['disable_purchases'] = config.disable_purchases
    ss['flux_count'] = len(config.flux_schedule)
    for name in DEFAULT_POPULATION_MIX:
        ss['pop_' + name] = float(config.population_mix.get(name, 0))
    for i, entry in enumerate(config.flux_schedule):
        ss[f'flux_month_{i}'] = entry['month']
        for name in DEFAULT_POPULATION_MIX:
            ss[f'flux_{i}_{name}'] = float(entry['weights'].get(name, 0))


def select_population():
    selected = ss['population_preset']
    if selected != '(custom)':
        try:
            set_population(AgentConfig.load(selected))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            ss['preset_error'] = str(exc)
            ss['population_preset'] = '(custom)'


def remove_entry(index):
    for i in range(index, ss['flux_count'] - 1):
        for key in ['month', *DEFAULT_POPULATION_MIX]:
            fmt = 'flux_month_{}' if key == 'month' else 'flux_{}_' + key
            ss[fmt.format(i)] = ss[fmt.format(i + 1)]
    ss['flux_count'] -= 1
    ss['population_preset'] = '(custom)'


def mix_controls(prefix, defaults):
    weights = {}
    for name in DEFAULT_POPULATION_MIX:
        key = prefix + name
        ss.setdefault(key, float(defaults.get(name, 0)))
        weights[name] = st.slider(name.replace('_', ' ').title(), 0., 1., step=.01, key=key)
    total = sum(weights.values())
    if total:
        st.caption("Normalised shares · " + " · ".join(
            f"{k.replace('_', ' ')} {w/total:.1%}" for k, w in weights.items() if w))
    else:
        st.error("Choose at least one type.")
    return weights


def reset_economy():
    ss.update({'param_' + key: value for key, value in SCENARIOS[ss['scenario']].params.items()})


def number(key, label, step, high=None, low=0., help=None):
    if type(step) is int:
        low = int(low)
    return st.number_input(label, min_value=low, max_value=high, step=step,
                           key='param_' + key, help=help, format='%d' if type(step) is int else '%.4f')


if 'restore' in ss:
    saved = ss.pop('restore')
    ss['result'] = saved
    restored = saved['params']
    ss.update(scenario=restored['scenario_name'], n_runs=restored['n_runs'],
              seed=restored['seed'], months=restored['timesteps'], population_preset='(custom)')
    reset_economy()
    ss.update({'param_' + k: v for k, v in restored['param_overrides'].items()})
    set_population(AgentConfig(**saved['agent_config']))

if 'scenario' not in ss:
    ss['scenario'] = 'bootstrap'
    reset_economy()
if 'flux_count' not in ss or 'pop_contributor' not in ss:
    set_population(AgentConfig())

with st.sidebar:
    scenario_name = st.selectbox('Preset scenario', list(SCENARIOS), key='scenario', on_change=reset_economy)
    st.caption(SCENARIOS[scenario_name].description)
    st.button("Reset economic parameters", on_click=reset_economy)
    st.header("Economic assumptions")
    st.caption("Rates are fractions. For example, 0.01 means 1%.")
    number('demurrage_rate', 'Monthly balance decay', .001, 1.)
    number('reward_per_issue', 'CC per verified issue', 10.)
    number('issues_per_user_month', 'Base issues per user per month', .1)
    with st.expander("Contributor decisions"):
        st.caption("Model 1 separates offers from decisions. Model 0 replays the historical work rule. "
                   "These are illustrative assumptions, not measured behaviour.")
        number('behavioural_work', 'Work model (1 = behavioural, 0 = historical)', 1, 1)
        number('task_fit', 'Share of tasks suitable for the recipient', .05, 1.)
        number('reward_reference', 'Usable CC for half the financial incentive', 5., low=.0001)
        number('merchant_access', 'Share of merchant spending capacity available', .05, 1.)
        number('cashout_policy', 'Cash-out policy (0 replay, 1 never, 2 conditional, 3 promised)', 1, 3)
        number('cashout_hearsay', 'Weight given to second-hand payout reports', .05, 1.)
        number('cashout_reliance', 'Maximum reliance on cash', .05, 1.)
        number('worker_cashout', 'Maximum share of available balance requested', .01, 1.)
        st.caption("Use 1 for a currency without redemption. Set the daily cap to zero with 2 or 3 "
                   "to block settlement. Policy 0 reproduces the old global confidence and paid-work rules.")
        number('crowd_share', 'Share potentially discouraged by token payments', .05, 1.)
        number('neutral_share', 'Share indifferent to the reward amount', .05, 1.)
        st.caption("The remaining share responds positively. The first two shares must sum to at most 1.")
        number('crowd_strength', 'Maximum relative loss of intrinsic motivation', .05, 1.)
        number('volunteer_support', 'Experience after work (0 poor, 0.5 neutral, 1 supportive)', .05, 1.)
        st.caption("Set merchant capacity to zero with policy 1 to close both routes.")
    number('growth_rate', 'Mean new users per month', 1, 200)
    number('verification_quality', 'Fraud detection probability', .05, 1.)
    with st.expander("Hypercert buyers and prices"):
        number('hypercert_sale_prob', 'Monthly external demand at full adoption', .1)
        number('community_buyer_multiplier', 'Community demand multiplier', .1)
        number('hypercert_min_price', 'Starting reference price (USD)', 10.)
        number('hypercert_max_price', 'Mature reference price (USD)', 100.)
        st.caption("Individual purchases vary around these prices. Starting price must not exceed mature price.")
        number('hypercert_no_sale_months', 'Months before external sales', 1)
        number('hypercert_budget', 'Combined monthly cash budget (USD)', 100.)
        number('hypercert_cc_fraction', 'Share of community bids in CC', .05, 1.)
    with st.expander("Opening balances, exchange and fees"):
        number('initial_supply', 'Opening supply (CC)', 10000.)
        number('initial_reserve', 'Opening cash (USD)', 1000.)
        number('r_target', 'Reserve target (USD)', 10000., low=1.)
        number('reserve_floor', 'Backing floor (USD per CC)', .01, 1.)
        number('daily_redemption_cap', 'Daily fraction of reserve available', .001, 1.)
        number('buy_premium', 'Premium on CC purchases', .01)
        number('access_fee_fraction', 'Access fee participation', .01, 1.)
        number('access_fee_amount', 'Access fee (CC)', 1.)
        number('transaction_fee_rate', 'Merchant transfer fee', .001, 1.)
    with st.expander("Speculation and reward dynamics"):
        number('speculation_intensity', 'Speculation intensity', .05)
        number('speculator_budget', 'Lifetime cash per speculator (USD)', 100.)
        number('risk_free_rate', 'Monthly opportunity cost', .0001)
        number('reward_pressure', 'Monthly reward pressure', .005)
        number('commons_internalization', 'Shared dilution awareness', .05, 1.)
        number('reward_brake_strength', 'Reward brake strength', .1)
        number('reward_max_multiple', 'Reward ceiling multiple', 1., low=1.)

    st.header("Agent population")
    st.selectbox('Load preset', ['(custom)', *AgentConfig.list_saved()],
                 key='population_preset', on_change=select_population)
    if 'preset_error' in ss:
        st.error(ss.pop('preset_error'))
    no_buys = st.checkbox("Disable CC and Hypercert purchases", key='disable_purchases',
                           help="Overrides buyer demand and speculative deposits. Local trade remains possible.")
    with st.expander("Initial population mix"):
        pop_mix = mix_controls('pop_', DEFAULT_POPULATION_MIX)
    with st.expander("Inflow schedule"):
        st.caption("New arrivals use the interpolated mix. Month 0 is before the first step.")
        if st.button("Add inflow entry"):
            ss['flux_count'] += 1
        flux = []
        for i in range(ss['flux_count']):
            key = f'flux_month_{i}'
            ss.setdefault(key, flux[-1]['month'] + 6 if flux else 0)
            month = st.number_input('Month', min_value=0, step=1, key=key)
            weights = mix_controls(f'flux_{i}_', pop_mix)
            flux.append(dict(month=month, weights=weights))
            st.button('Remove entry', key=f'remove_{i}', on_click=remove_entry, args=(i,))
            st.divider()
        if not flux:
            st.caption("New arrivals use the initial population mix.")
    config = None
    try:
        config = AgentConfig("dashboard", pop_mix, flux, no_buys)
    except ValueError as exc:
        st.error(str(exc))
    with st.expander("Save agent configuration"):
        save_name = st.text_input("Config name", "my_config")
        if st.button("Save current config", disabled=config is None):
            try:
                if f'{save_name}.json' in AgentConfig.list_saved():
                    st.warning("Name already exists. Choose another name.")
                else:
                    path = AgentConfig(save_name, pop_mix, flux, no_buys).save()
                    st.success(f"Saved {path.name}")
            except (OSError, ValueError) as exc:
                st.error(str(exc))

    st.header("Simulation")
    ss.setdefault("months", 36)
    ss.setdefault("seed", 42)
    n_runs = st.slider("Monte Carlo runs", 1, 100, key='n_runs')
    seed = st.number_input("Random seed", min_value=0, step=1, key='seed')
    months = st.slider("Horizon in months", 1, 240, key='months')
    params = dict(scenario_name=scenario_name, n_runs=n_runs, seed=seed, timesteps=months,
                  param_overrides={k: ss['param_'+k] for k in SCENARIOS[scenario_name].params})
    run_button = st.button("Run simulation", type="primary", disabled=config is None)

if run_button:
    progress = st.progress(0)
    steps = 0

    def show_progress(month, total):
        global steps
        steps += 1
        if steps == n_runs * total or steps % max(1, n_runs * total // 200) == 0:
            progress.progress(steps / (n_runs * total),
                              text=f"Run {(steps-1)//total+1}/{n_runs} · month {month}/{total}")

    try:
        results = run_simulation(**params, agent_config=config, progress_cb=show_progress, compact=True)
        ss['result'] = snapshot(results, params, config)
    except (ValueError, ArithmeticError, RuntimeError) as exc:
        st.error(f"Simulation stopped. {exc}")
    finally:
        progress.empty()

with st.sidebar:
    with st.expander("Save or load results"):
        label = st.text_input("Result name", value=f"run_{datetime.now():%Y%m%d_%H%M}")
        if st.button("Save current results", disabled='result' not in ss):
            try:
                path = save_result(RESULTS, label, ss['result'])
                st.success(f"Saved {path.name}")
            except (ValueError, OSError) as exc:
                st.error(str(exc))
        paths = sorted(RESULTS.glob("*.json.gz"), key=lambda f: f.stat().st_mtime, reverse=True)
        if paths:
            selected = st.selectbox("Saved result", paths, format_func=lambda f: f.name)
            if st.button("Load saved result"):
                try:
                    ss['restore'] = load_result(selected)
                    st.rerun()
                except (AttributeError, KeyError, OSError, TypeError, ValueError, EOFError, OverflowError) as exc:
                    st.error(f"Cannot load this result. {exc}")
        if any(RESULTS.glob('*.pkl')):
            st.caption("Legacy pickle files remain on disk. Use the old version to inspect pre-repair runs.")

if 'result' not in ss:
    st.info("Select a scenario and run the simulation. Use funded_reference to compare funded shocks.")
    st.stop()

result = ss['result']
df = result['df']
stored = result['params']
st.subheader(f"{stored['scenario_name']} · {stored['n_runs']} run(s) · {stored['timesteps']} months")
if params != stored or config is None or snapshot(df, params, config)['agent_config'] != result['agent_config']:
    st.warning("Controls have changed. The charts and Save button still use the last completed run.")
with st.expander("Settings used for these results"):
    st.json(dict(**stored, agent_config=result['agent_config']))

def trend(title, primary, secondary=(), reference=None):
    """Show the same run statistic on all time series, including cash and queues."""
    multi = stored['n_runs'] > 1
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    for key, name, colour in (*primary, *secondary):
        is_right = (key, name, colour) in secondary
        grouped = df.groupby('timestep')[key]
        med = grouped.median()
        if multi:
            for quantile in (.1, .9):
                fig.add_trace(go.Scatter(x=med.index, y=grouped.quantile(quantile),
                                         mode='lines', line=dict(width=0), showlegend=False,
                                         fill='tonexty' if quantile == .9 else None,
                                         fillcolor=colour.replace('1)', '0.14)'), hoverinfo='skip'),
                              secondary_y=is_right)
        fig.add_trace(go.Scatter(x=med.index, y=med, name=name,
                                 mode='lines+markers' if len(med) == 1 else 'lines',
                                 line=dict(color=colour)), secondary_y=is_right)
    if reference is not None:
        fig.add_hline(y=reference, line_dash='dot', line_color='gray')
    fig.update_yaxes(title_text=primary[0][1], secondary_y=False)
    if secondary:
        fig.update_yaxes(title_text=secondary[0][1], secondary_y=True)
    fig.update_layout(height=335, margin=dict(t=12, b=20), xaxis_title="Month",
                      legend=dict(orientation="h", y=-.25), hovermode="x unified")
    st.subheader(title)
    st.plotly_chart(fig)


blue, green, red = ('rgba(29,100,172,1)', 'rgba(25,126,91,1)', 'rgba(186,65,41,1)')
last = df.groupby('run').tail(1)
m1, m2, m3 = st.columns(3)
m1.metric("Cash-outs open at end", f"{last.exchange_open.sum()} / {len(last)}")
m2.metric("Median closing queue", f"{last.queued_cc.median():,.0f} CC")
m3.metric("Median closing reserve", f"{last.reserve_fiat.median():,.0f} USD")
if 'follow_up' in df:
    st.subheader("Did first-time workers return the following month?")
    totals = df[['follow_up', 'offered', 'returned', 'declined', 'no_offer']].sum()

    def share(n, d):
        return f"{n:,} of {d:,} ({n/d:.1%})" if d else "no observations"

    st.write(f"Overall return — {share(totals.returned, totals.follow_up)}. "
             f"With a suitable offer — {share(totals.returned, totals.offered)}.")
    st.write(f"{totals.no_offer:,} had no suitable offer, including unavailable workers. "
             f"{totals.declined:,} declined every suitable offer.")
    if 'missed_no_task' in df:
        misses = df.filter(regex='^missed_').sum()
        st.write(f"No suitable offer — no task available {misses.missed_no_task:,}, "
                 f"unsuitable tasks {misses.missed_unsuitable:,}, inactive {misses.missed_inactive:,}, "
                 f"left {misses.missed_left:,}, panic {misses.missed_panic:,}, "
                 f"large withdrawal event {misses.missed_whale:,}.")
    st.caption("People pooled across draws, excluding first work in the final month. "
               "Multiple tasks in one month count as one working month. "
               "Simulated decisions depend on assumed task fit, motivation, confidence and usable rewards.")
else:
    st.caption("Historical work model. Suitable offers and declines were not recorded.")

st.caption("Monthly medians with 10th–90th percentile bands across draws. Quotes can exist while "
           "cash-outs are blocked by supply, backing or a zero daily limit." if len(last) > 1 else
           "One draw. Quotes can exist while cash-outs are blocked by supply, backing or a zero daily limit.")
left, right = st.columns(2)
with left:
    trend("Supply and reserve", [('supply', 'Supply (CC)', blue)], [('reserve_fiat', 'Cash (USD)', green)])
    trend("Backing ratio", [('backing_ratio', 'Cash per CC', green)],
          reference=stored['param_overrides']['reserve_floor'])
    trend("Pending withdrawals", [('queued_cc', 'Queued CC', red)])
with right:
    trend("Indicative exchange rate", [('exchange_rate', 'USD per CC', blue)], reference=1.)
    trend("Agents and confidence", [('n_agents', 'Members', blue), ('n_panicking', 'Panicking', red)],
          [('avg_confidence', 'Mean confidence', green)])
    trend("Participation", [('avg_activity', 'Mean activity', blue), ('avg_acceptance', 'Acceptance', green)])

st.subheader("Inspect one draw")
draw = st.selectbox("Draw", last['run'].tolist())
final = last.loc[last['run'] == draw].iloc[0]
events = pd.DataFrame(final.events_log)
new = events.new_redemptions.sum()
paid = events.redemptions.sum()
st.write(f"New requests {new:,.2f} CC · Settled {paid:,.2f} CC · Lost to decay while waiting "
         f"{events.queue_decay.sum():,.2f} CC · Pending {final.queued_cc:,.2f} CC")
if not new:
    st.info("No withdrawal requests in this draw. Check eligibility before inferring liquidity.")
if not events.reserve_in_hypercerts.sum():
    st.info("No cash received for Hypercerts in this draw.")
left, right = st.columns(2)
with left:
    fig = go.Figure(go.Histogram(x=final.confidences, nbinsx=20))
    fig.update_layout(title="Closing confidence distribution", height=330, xaxis_title='Confidence')
    st.plotly_chart(fig)
with right:
    # CC-funded sales must not lower the mean USD price.
    cash_count = events.hc_sold_count - (events.hypercert_cc_burn > 0).astype(int)
    prices = events.reserve_in_hypercerts.div(cash_count.where(cash_count > 0))
    fig = go.Figure(go.Scatter(x=events.timestep, y=prices, mode="markers+lines"))
    fig.update_layout(title="Realised Hypercert price", height=330, yaxis_title='USD per cash sale',
                      xaxis_title="Month")
    st.plotly_chart(fig)

counts = pd.DataFrame(events.agent_types.tolist()).fillna(0)
fig = go.Figure()
for key in counts:
    fig.add_trace(go.Scatter(x=events.timestep, y=counts[key],
                             name=key.replace('_', ' ').title(), stackgroup='one'))
fig.update_layout(title='Member mix at month start', height=330, xaxis_title="Month")
st.plotly_chart(fig)

notes = [{'Month': month, 'Event': message}
         for month, messages in zip(events.timestep, events.notable_events) for message in messages]
if notes:
    with st.expander("Notable events"):
        st.dataframe(pd.DataFrame(notes), hide_index=True)
st.subheader("Monthly ledger")
st.caption("Opening member counts and confidence include the current shock. Closing values follow "
           "settlement and new issuance. Desired withdrawals include carried requests after decay.")
table = events.drop(columns=['event', 'notable_events', 'agent_types', 'panicking_by_type'])
table['panicking_by_type'] = events.panicking_by_type.map(
    lambda counts: ', '.join(f'{key} {count}' for key, count in counts.items()))
st.dataframe(table, hide_index=True)
st.download_button("Download draw as CSV", table.to_csv(index=False),
                   f"{stored['scenario_name']}-draw-{draw}.csv", "text/csv")
