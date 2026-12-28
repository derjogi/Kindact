"""Reproduce the cross-preset checks and emit one CSV row per draw to stdout."""
import csv
from math import isclose
import sys

from kindact_sim.agent_config import AgentConfig
from kindact_sim.run import run_simulation
from kindact_sim.scenarios import SCENARIOS


def sweep():
    for preset in ('default', 'pessimistic', 'realistic_adoption', '69NoPurchases'):
        population = AgentConfig.load(preset + '.json')
        for scenario in SCENARIOS:
            frame = run_simulation(scenario, n_runs=3, seed=42, timesteps=36,
                                   agent_config=population, compact=True)
            assert len(frame) == 108
            for draw, rows in frame.groupby('run'):
                last = rows.iloc[-1]
                log = last.events_log
                assert [e['timestep'] for e in log] == list(range(1, 37))

                def total(column):
                    return sum(e[column] for e in log)

                cash_in = total('reserve_in_purchases') + total('reserve_in_hypercerts')
                cash_out = total('reserve_out_redemptions')
                assert isclose(log[0]['reserve_before'] + cash_in - cash_out,
                               last.reserve_fiat, abs_tol=1e-7)
                assert isclose(total('new_redemptions') - total('redemptions') - total('queue_decay'),
                               last.queued_cc, abs_tol=1e-7)
                if scenario == 'no_buyers' or population.disable_purchases:
                    assert cash_in == 0
                if scenario == 'bank_run':
                    assert total('confidence_shock') == .7
                    assert 0 < log[0]['redemptions'] < log[0]['desired_redemptions']
                if scenario == 'whale_dump':
                    assert log[15]['whale_requested_cc'] > 0
                if scenario == 'buyer_exit':
                    assert not any(e['reserve_in_hypercerts'] for e in log[12:])
                yield (preset, scenario, draw, last.supply, last.reserve_fiat, cash_in, cash_out,
                       total('new_redemptions'), total('redemptions'), total('queue_decay'),
                       last.queued_cc, last.exchange_open)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O so assertions are enabled')
    writer = csv.writer(sys.stdout)
    writer.writerow(['population', 'scenario', 'draw', 'supply_cc', 'reserve_usd', 'in_usd',
                     'paid_usd', 'requested_cc', 'paid_cc', 'decay_pending_cc', 'pending_cc', 'open'])
    writer.writerows(sweep())
