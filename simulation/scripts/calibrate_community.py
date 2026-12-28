"""Write a reproducible baseline diagnostic to standard output."""
import argparse
import sys

import pandas as pd

from kindact_sim.calibration import calibrate
from kindact_sim.comparison import Settings


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observations', help='Aggregate CSV, see docs/calibration.md')
    parser.add_argument('--population', type=int, default=1000)
    parser.add_argument('--draws', type=int, default=6)
    parser.add_argument('--seed', type=int, default=4200)
    args = parser.parse_args()
    settings = Settings(population=args.population, seed=args.seed)
    targets = pd.read_csv(args.observations) if args.observations else None
    calibrate(settings, targets, args.draws).to_csv(sys.stdout, index=False, float_format='%.6f')
