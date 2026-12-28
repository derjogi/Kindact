"""Generate paired policy comparisons and an exploratory sensitivity table."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

from kindact_sim.comparison import Settings
from kindact_sim.study import BOUNDS, POLICIES, screening, study


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--points', type=int, default=35)
    parser.add_argument('--population', type=int, default=250)
    parser.add_argument('--months', type=int, default=36)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--directory', type=Path, default=Path('results/study'))
    args = parser.parse_args()
    base = Settings(population=args.population, months=args.months, seed=args.seed,
                    shock_month=max(1, args.months // 2 + 1))
    output = args.directory
    output.mkdir(exist_ok=True, parents=True)
    results = study(base, args.points)
    manifest = dict(base=asdict(base), points=args.points, bounds=BOUNDS, policies=POLICIES)
    (output / 'settings.json').write_text(json.dumps(manifest, indent=2) + '\n')
    results.to_csv(output / 'draws.csv', index=False, float_format='%.6f')
    screening(results).to_csv(output / 'sensitivity.csv', float_format='%.4f')
    full = results[results.arm == 'kindact']
    table = full.groupby('policy').agg(
        paths=('draw', 'size'), solvent=('solvent', 'sum'), sustainable=('sustainable', 'sum'),
        median_coverage=('coverage', 'median'), median_ops_gap_usd=('operating_gap', 'median'),
        median_reserve_change_usd=('reserve_change', 'median'), median_payment_ratio=('service_ratio', 'median'),
        median_extra_benefit=('delta_benefit', 'median'), recovered=('recovery_months', 'count'))
    # Empty recovery entries mean no shock was applied.
    table.loc[~table.index.isin(['disaster', 'permanent withdrawal']), 'recovered'] = None
    table.to_csv(output / 'summary.csv', float_format='%.4f')
    print(table.to_string())
