"""Twenty-year stability and accounting checks at three population sizes."""
from kindact_sim.comparison import Settings, compare, summarize


if __name__ == '__main__':
    for n in (100, 1_000, 10_000):
        s = Settings(population=n, months=240, seed=42, shock='funding_loss',
                     shock_month=61, shock_duration=12)
        frame = compare(s)
        if len(frame) != 720 or frame.isna().any().any():
            raise ArithmeticError('Incomplete scale check')
        if frame.groupby('month').needs_created.nunique().max() != 1:
            raise ArithmeticError('Unpaired need draws')
        full = summarize(frame).iloc[-1]
        print(n, 'residents, 3 arms at 240 months, first shortfall', full.first_shortfall,
              'month(s), closing operating arrears USD', round(full.arrears, 2), flush=True)
