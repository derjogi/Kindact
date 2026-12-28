"""Reproduce the behavioural sensitivity check. All rates pool people across draws."""
import csv
import sys

from kindact_sim.run import run_simulation


def compare():
    cases = [
        ('reference', {}), ('zero reward', dict(reward_per_issue=0)),
        ('token reward', dict(reward_per_issue=5)),
        ('double reward', dict(reward_per_issue=100)),
        ('no merchants', dict(merchant_access=0)), ('never offered', dict(cashout_policy=1)),
        ('conditional blocked', dict(daily_redemption_cap=0)),
        ('promised blocked', dict(cashout_policy=3, daily_redemption_cap=0)),
        ('neither', dict(merchant_access=0, cashout_policy=1)),
        ('old reference', dict(cashout_policy=0)),
        ('old blocked', dict(cashout_policy=0, daily_redemption_cap=0)),
        ('half fit', dict(task_fit=.4)), ('low support', dict(volunteer_support=.1)),
        ('high support', dict(volunteer_support=.9)),
    ]
    for profile, crowd, neutral in [('responsive', .05, .15), ('mixed', .25, .25),
                                    ('sceptical', .6, .3)]:
        for name, changes in cases:
            params = dict(changes, crowd_share=crowd, neutral_share=neutral)
            df = run_simulation('funded_reference', n_runs=20, timesteps=12, seed=42,
                                compact=True, param_overrides=params)
            assert (df.follow_up == df.no_offer + df.declined + df.returned).all()
            assert (df.completed_tasks <= df.feasible_offers).all()
            assert (df.filter(regex='^missed_').sum(axis=1) == df.no_offer).all()
            tasks = df.groupby('run').completed_tasks.sum()
            yield (profile, name, int(tasks.sum()), *tasks.quantile([.1, .5, .9]).round(1),
                   int(df.follow_up.sum()), int(df.offered.sum()), int(df.returned.sum()),
                   round(df.groupby('run').tail(1).reserve_fiat.median()),
                   int(df.missed_panic.sum()), int(df.missed_no_task.sum()),
                   int(df.missed_unsuitable.sum()), round(df.groupby('run').tail(1).queued_cc.median()))


if __name__ == '__main__':
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow('profile case tasks tasks_p10 tasks_p50 tasks_p90 followed offered returned median_USD panic no_task unsuitable median_queued_CC'.split())
    writer.writerows(compare())
