"""Reproduce the behavioural sensitivity check. All rates pool people across draws."""
import csv
import sys

from kindact_sim.run import run_simulation


def compare():
    cases = [
        ('reference', {}), ('zero reward', dict(reward_per_issue=0)),
        ('token reward', dict(reward_per_issue=5)),
        ('double reward', dict(reward_per_issue=100)),
        ('no merchants', dict(merchant_access=0)), ('no cash', dict(daily_redemption_cap=0)),
        ('neither', dict(merchant_access=0, daily_redemption_cap=0)),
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
            tasks = df.groupby('run').completed_tasks.sum()
            yield (profile, name, int(tasks.sum()), *tasks.quantile([.1, .5, .9]).round(1),
                   int(df.follow_up.sum()), int(df.offered.sum()), int(df.returned.sum()),
                   round(df.groupby('run').tail(1).reserve_fiat.median()))


if __name__ == '__main__':
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow('profile case tasks tasks_p10 tasks_p50 tasks_p90 followed offered returned median_USD'.split())
    writer.writerows(compare())
