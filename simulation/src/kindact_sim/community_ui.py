"""Interactive comparisons of paired communities and financial stress tests."""
from dataclasses import asdict
import io
import json
from zipfile import ZipFile, ZIP_DEFLATED

import streamlit as st

from kindact_sim.feasibility import funding_window, monthly_contract
from kindact_sim.comparison import PROFILES, Settings, compare, sensitivity, summarize


def _controls():
    defaults = asdict(Settings())
    values = {}

    def select(k, label, options):
        choices = list(options)
        values[k] = st.selectbox(label, choices, index=choices.index(defaults[k]),
                                 key='cc_' + k, format_func=lambda x: x.replace('_', ' ').title())

    def number(k, label, step=.01, limit=1., low=0.):
        if type(step) is int:
            low = int(low)
        values[k] = st.number_input(label, value=defaults[k], min_value=low, max_value=limit,
                                    step=step, key='cc_' + k)

    with st.form('community_settings'):
        a, b, c = st.columns(3)
        with a:
            select('profile', 'Community', PROFILES)
            number('population', 'Residents', 1, 10000, 10)
            number('months', 'Months', 1, 240, 1)
        with b:
            select('theory', 'Motivation', ['mixed', 'economic', 'intrinsic', 'crowding', 'reciprocity'])
            draws = st.number_input('Paired draws', 1, 100, 3, 1, key='cc_draws')
            number('seed', 'Starting seed', 1, 2**31 - 1)
        with c:
            select('shock', 'Stress test', ['none', 'recession', 'disaster', 'funding_loss',
                                           'outage', 'withdrawal'])
            number('shock_month', 'First affected month', 1, 240, 1)
            number('shock_duration', 'Temporary shock length in months', 1, 240, 1)
        st.caption("Withdrawal removes Kindact permanently. Enter rates as fractions, e.g. 0.05 for 5%.")
        with st.expander("Operating costs, income and cash reserve", expanded=True):
            a, b, c = st.columns(3)
            with a:
                number('operating_cost', 'Monthly operating cost (USD)', 10., None)
                number('initial_runway', 'Opening operating cash (USD)', 100., None)
                number('monthly_grant', 'Monthly grant (USD)', 100., None)
                number('fee_rate', 'Transaction fee rate')
                number('access_fee', 'Access fee per active member (USD)', .1, None)
            with b:
                number('external_budget', 'Monthly Hypercert buyer budget (USD)', 100., None)
                number('price', 'Hypercert price (USD)', 1., None)
                number('sale_probability', 'Hypercert sale probability')
                number('reserve_share', 'Share of retained sales allocated to reserve')
                number('buy_budget', 'Monthly CC purchases (USD)', 10., None)
            with c:
                number('initial_reserve', 'Opening cash reserve (USD)', 1000., None)
                number('initial_supply', 'Opening supply (CC)', 1000., None)
                number('demurrage', 'Monthly balance decay', .001)
                number('reserve_floor', 'Reserve floor (USD per CC)')
                number('gate', 'Supply threshold (CC)', 1000., None)
            values['replenish_reserve'] = st.checkbox(
                'Use spare earnings to restore the opening reserve', key='cc_replenish_reserve',
                help='After payouts and bills, keep the opening operating cash intact. '
                     'Grants do not count as earnings. Transfers are available next month.')
        with st.expander("Hypercert access rights and repeat buyers"):
            st.caption("Assume each purchase grants one year of access. Every renewal uses another "
                       "certificate from existing stock. A renewal rate of zero keeps ordinary sales.")
            a, b, c = st.columns(3)
            with a:
                number('renewal_rate', 'Buyer renewal rate', .05)
                select('renewal_mode', 'Who returns?', ['annual', 'loyal'])
            with b:
                select('renewal_budget', 'Renewal budget', ['shared', 'additional'])
                number('provider_share', 'Share paid to the resource provider', .05)
            with c:
                number('sales_start_month', 'First sales month', 1, 241, 1)
                number('rights_start_month', 'First month granting rights', 1, 241, 1)
            st.caption("Annual draws a fresh decision every year. Loyal draws once per new buyer. "
                       "Returning buyers get priority. Shared uses the same monthly budget. "
                       "Additional assumes renewals bring their own money. Missed renewals lapse.")
        with st.expander("Variable costs, cash demand and launch"):
            a, b, c = st.columns(3)
            with a:
                number('infrastructure_cost', 'Cost per active member (USD)', .1, None)
                number('review_cost', 'Cost per full review (USD)', .1, None)
                number('coordination_cost_share', 'Cost share for coordination alone')
                number('fee_deterrence', 'Membership fee deterrence multiplier', .5, None)
            with b:
                number('cash_demand', 'Cash demand fraction')
                number('reach', 'Weight on peer withdrawal experiences')
            with c:
                select('launch', 'Initial CC distribution', ['equal', 'members', 'empty'])
                number('reserve_target', 'Reserve target (USD)', 1000., None, .01)
        with st.expander("Baseline access and informal help"):
            st.caption("Multiply baseline access probabilities by these factors, capped at 100%. "
                       "Use the calibration report to check the choice against local observations.")
            a, b, c = st.columns(3)
            with a:
                number('formal_scale', 'Organisation access multiplier', .1, None)
            with b:
                number('informal_scale', 'Informal availability multiplier', .1, None)
            with c:
                number('short_help_rate', 'Chance of a brief request', .05)
        with st.expander("Participation, incentives and redemption"):
            a, b, c = st.columns(3)
            with a:
                select('reward_rule', 'Reward basis', ['flat', 'effort', 'scarcity', 'impact'])
                number('reward', 'Base reward (CC)', 5., None)
                number('verification', 'Verification quality')
                number('strategic_share', 'Strategic participant share')
                number('task_fit', 'Task fit')
            with b:
                select('network', 'Network', ['local', 'global'])
                number('support', 'Support')
                number('recognition', 'Recognition')
                number('initial_adoption', 'Initial platform adoption')
                number('merchant_share', 'Merchant share')
            with c:
                select('governance', 'Governance', ['equal', 'weighted', 'captured'])
                select('redemption', 'Redemption', ['never', 'promised', 'limited', 'open'])
                number('daily_cap', 'Daily payout cap')
        st.caption("Start small. Sensitivity repeats the experiment under multiple policy changes. "
                   "Use the Python runner for large studies.")
        run = st.form_submit_button("Compare communities", type='primary')
        vary = st.form_submit_button("Compare and test sensitivity")
    return values, draws, run, vary


def _export(config, draws, monthly, summary, variants):
    buf = io.BytesIO()
    with ZipFile(buf, mode='w', compression=ZIP_DEFLATED) as z:
        z.writestr('settings.json', json.dumps(dict(settings=asdict(config), draws=draws), indent=2))
        z.writestr('monthly.csv', monthly.to_csv(index=False))
        z.writestr('summary.csv', summary.to_csv(index=False))
        z.writestr('funding.csv', funding_window(monthly, config).to_csv(index=False))
        if variants is not None:
            z.writestr('sensitivity.csv', variants.to_csv(index=False))
    return buf.getvalue()


def _show(config, draws, monthly, summary, variants):
    st.subheader("Can Kindact cover its costs?")
    st.caption(f"Last completed run · {config.profile} · {config.theory} · "
               f"{config.population:,} residents · {config.months} months · {draws} paired draws · "
               f"{config.shock.replace('_', ' ')} shock · seed {config.seed}")
    full = summary[summary.arm == 'kindact']
    rows = monthly[monthly.arm == 'kindact']
    a, b, c, d = st.columns(4)
    a.metric("Draws passing solvency check", f"{full.solvent.sum()} / {draws}")
    b.metric("Median earned cost coverage", f"{full.coverage.median():.1%}"
             if full.operating_cost.gt(0).any() else "No cost basis")
    c.metric("Median unpaid bills", f"USD {full.arrears.median():,.0f}")
    d.metric("Median closing queue", f"{full.queue.median():,.0f} CC")
    st.caption("Solvency checks for unpaid bills and reserve floor breaches during this run. "
               "Coverage compares earned operating income with costs. Opening funds and grants "
               "can keep the bills paid even with coverage below 100%. A queue can persist while solvent.")
    st.write(f"**{int(full.sustainable.sum())} of {draws}** draws passed the stricter sustainability check.")
    st.caption("A pass also requires earned income to cover costs, a reserve that ends at or above "
               "its opening value, continuous operation, payment of at least 95% of requested CC and "
               "an open exchange at the start of at least 95% of months when offered. "
               "This check covers the selected horizon only. Remove outside buyers and grants "
               "to test whether a pass depends on them.")
    if config.redemption != 'never' and not full.withdrawals.gt(0).any():
        st.info("No withdrawal requests were submitted. Payment capacity remains untested.")
    if config.redemption != 'never':
        observed = full.loc[full.withdrawals > 0, 'service_ratio']
        service = f"{observed.median():.1%}" if len(observed) else "unobserved"
        st.write(f"**{int(full.sustainable_daily.sum())} of {draws}** draws also pass with withdrawals "
                 "available on at least 95% of days.")
        st.caption(f"Median share of months starting open {full.availability_ratio.median():.1%}. "
                   f"Median share of days open {full.daily_availability_ratio.median():.1%}. "
                   f"Median settlement share where requests were made {service}. "
                   "Open days include days without requests. A payment can close the exchange mid-month.")
    if config.renewal_rate:
        st.write("**Repeat buyers across all draws**")
        st.write(f"{int(full.first_sales.sum()):,} first purchases. "
                 f"{int(full.renewals.sum()):,} of {int(full.renewal_attempts.sum()):,} renewal attempts filled.")
        if not full.renewal_attempts.any():
            st.caption("No renewals came due in this run. Allow at least 12 months after a qualifying sale.")
    st.write("**Where the cash goes**")
    accounts = full[['operating_cost', 'operating_revenue', 'grants', 'operating_gap',
                     'gross_sales_usd', 'provider_usd', 'sales_usd', 'reserve_transfer_usd',
                     'cash_paid', 'reserve_change', 'reserve']].rename(columns={
        'operating_cost': 'Operating costs', 'operating_revenue': 'Retained for operations',
        'grants': 'Grants', 'operating_gap': 'Costs less earnings',
        'gross_sales_usd': 'Gross Hypercert sales', 'provider_usd': 'Provider payments',
        'sales_usd': 'Net Hypercert sales', 'reserve_transfer_usd': 'Moved to reserve', 'cash_paid': 'Paid out',
        'reserve_change': 'Reserve change', 'reserve': 'Closing reserve'})
    st.dataframe(accounts.quantile([.1, .5, .9]).rename(
        index={.1: 'P10', .5: 'Median', .9: 'P90'}).round(2))
    st.caption("USD per draw. Net sales are split after provider payments. Transfers reduce operating income. "
               "Positive costs less earnings indicate an operating gap before grants.")
    with st.expander("Could a different sales split cover both accounts?", expanded=True):
        window = funding_window(monthly, config)
        st.write(f"The selected split fits **{window.current_split_fits.sum()} of {draws}** paths. "
                 f"At least one fixed split fits **{window.feasible.sum()} of {draws}** paths.")
        st.caption("Assume identical spending, net sales and actual payouts, with grants, transfers and "
                   "new CC purchases removed. Replenish starting balances by the end and check both accounts "
                   "each month. This excludes unpaid claims. Re-run a candidate split to test feedback.")
        if window.feasible.all():
            low, high = window.min_reserve_share.max(), window.max_reserve_share.min()
            if low <= high:
                st.write(f"Reserve allocation common to all tested paths — {low:.2%} to {high:.2%}.")
            else:
                st.write("No single split fits all draws.")
        st.dataframe(window.round(4))
    if config.redemption == 'never':
        st.info("Cash-out was never offered. The reserve floor does not apply.")
        with st.expander("What monthly funding would cover the service?", expanded=True):
            st.caption("Assume a partner pays before bills fall due and there is no other income. "
                       "The minimum covers each month's bills and restores opening operating cash "
                       "by the end. Each draw keeps its original activity and costs.")
            charges = monthly[monthly.arm != 'conventional'].groupby(['draw', 'arm']).operating_cost
            needed = charges.apply(lambda costs: monthly_contract(costs, config.initial_runway)).unstack()
            st.dataframe(needed.rename(columns={'coordination': 'Coordination alone (USD/month)',
                                                'kindact': 'With credits (USD/month)'}).round(2))
            st.caption(f"Coordination alone uses {config.coordination_cost_share:.0%} of fixed and "
                       "per-member costs. Set that share to 1 for an equal-cost comparison.")
    if draws == 1:
        st.caption("One draw shows one possible path. Use more draws to study variation.")
    metric = st.selectbox("Monthly medians across draws", [
        'operating_balance', 'reserve', 'queue', 'backing', 'unfunded_cost',
        'cash_paid', 'sales_usd', 'fees_usd', 'external_cash', 'trade_cc', 'supply',
        'open_days', 'reserve_transfer_usd', 'renewal_attempts', 'renewals', 'first_sales', 'provider_usd'],
        format_func=lambda k: k.replace('_', ' ').title())
    st.line_chart(rows.groupby('month')[metric].median())
    st.subheader("What changes for residents?")
    st.caption("Medians across draws. Compare the same residents with existing services, "
               "coordination alone and the full currency mechanism. Benefit uses model units.")
    outcomes = ['resolved', 'benefit', 'unmet', 'volunteer_hours', 'paid_hours',
                'platform_hours', 'short_help', 'gini', 'active_ties', 'burnout_count']
    view = summary.groupby('arm')[outcomes].median()
    # Currency inequality is undefined without currency.
    view.loc[['conventional', 'coordination'], 'gini'] = float('nan')
    st.dataframe(view.reindex(['conventional', 'coordination', 'kindact']).round(3))
    st.write("**Additional effect of the currency over coordination alone**")
    st.caption("Each difference uses the same draw. Percentiles show the spread of simulated "
               "differences across draws, not real-world confidence intervals.")
    paired = summary.set_index(['arm', 'draw'])[outcomes].drop(columns='gini')
    differences = paired.loc['kindact'] - paired.loc['coordination']
    st.dataframe(differences.quantile([.1, .5, .9]).rename(index={.1:'P10', .5:'Median', .9:'P90'}).round(3))
    st.subheader("What happened to first-time contributors?")
    follow = summary[summary.arm != 'conventional'].groupby('arm')[
        ['follow_up', 'offered', 'no_offer', 'declined', 'unfinished', 'returned']].sum()
    for col, denom in [('overall_pct', 'follow_up'), ('when_offered_pct', 'offered')]:
        follow[col] = (100 * follow.returned / follow[denom].where(follow[denom] > 0)).round(1)
    st.dataframe(follow)
    st.caption("Pooled across draws. A return requires another successful task the next month. "
               "Blank percentages have no eligible denominator. Final-month first workers are excluded.")
    if variants is not None:
        st.subheader("Which changes affect solvency?")
        grouped = variants[variants.arm == 'kindact'].groupby('variant')
        table = grouped[['coverage', 'unfunded_cost', 'queue', 'benefit']].median()
        table.insert(0, 'share_sustainable', grouped.sustainable.mean())
        table.insert(0, 'share_solvent', grouped.solvent.mean())
        st.caption("Share of draws passing the solvency check and median outcomes for each variant.")
        st.dataframe(table.round(3))
    with st.expander("Completed settings and individual draws"):
        st.json(asdict(config))
        st.dataframe(summary)
    st.download_button("Download settings and results", _export(config, draws, monthly, summary, variants),
                       file_name="kindact-comparison.zip", mime="application/zip")


def render():
    st.title("Community comparison")
    st.caption("Synthetic communities. Use these scenarios to test assumptions before a pilot.")
    values, draws, run, vary = _controls()
    if run or vary:
        try:
            if values['shock'] != 'none' and values['shock_month'] > values['months']:
                raise ValueError("Choose a shock month inside the simulation horizon.")
            config = Settings(**values)
            with st.spinner("Running matched communities…"):
                monthly = compare(config, draws=draws)
                summary = summarize(monthly)
                variants = sensitivity(config, draws=draws) if vary else None
            st.session_state.community_result = config, draws, monthly, summary, variants
        except ValueError as exc:
            st.error(str(exc))
    if 'community_result' in st.session_state:
        result = st.session_state.community_result
        if draws != result[1] or any(asdict(result[0])[k] != v for k, v in values.items()):
            st.warning("The last completed run is shown. Submit again to apply changes.")
        _show(*result)
