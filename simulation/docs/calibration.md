# Checking the baseline against volunteering surveys

The [2025 ABS General Social Survey](https://www.abs.gov.au/statistics/people/people-and-communities/general-social-survey-summary-results-australia/2025)
gives an Australian benchmark. The [ABS methodology](https://www.abs.gov.au/methodologies/general-social-survey-summary-results-australia-methodology/2025)
uses **12 months** for help through an organisation and **four weeks** for informal help.
These groups overlap. The [ABS social connections series](https://www.abs.gov.au/statistics/measuring-what-matters/measuring-what-matters-themes-and-indicators/cohesive/social-connections)
provides the later national comparison.

## What was fitted

Use only the conventional arm. For annual formal work, count each adult with at least
one formal work attempt in 12 months. For informal work, average 12 monthly shares
of adults providing unpaid assistance outside the household, including brief errands.
The model uses a whole month as a proxy for four weeks. It does not distinguish
nonresident relatives or every kind of assistance measured by ABS. Ticketed work alone
grossly understated informal help in the first diagnostic. Brief help uses real time
and can be displaced by other work. Its frequency is an illustrative assumption.

Training uses the 2025 national rates of 23% formal and 30% informal. Select multipliers
for access to organisations and availability for informal help from a grid of 100 pairs,
minimising root mean square error across the two rates. Multiply each profile's access
probabilities by these factors, capped at 1. Each pair uses six common seeds and
1,000 residents per draw. Hold the resulting multipliers fixed across the arms.
The dashboard defaults remain 1 and 1. To reproduce the national fit, enter
**1.2 for organisation access and 1.1 for informal availability** in Baseline access.
The [funding experiment](funding.md) uses this pair. The broader sensitivity study
retains the original priors to test an alternative population.

## Transfer checks

[Detailed results](community-calibration.csv) use separate seeds for evaluation.
The fitted national proxy gave 22.8% formal and 31.1% informal during training.
On fresh seeds, it gave 23.8% and 31.6% against the later 23% and 32% observations.
The urban profile gave 19.0% formal against 21% in major cities. The rural profile
gave 30.6% against 28% in outer regional Australia. Do not treat these as matched
geographic units. A suburban population is a rough national proxy. The model
contains no Australian survey weights, regional age structure or year trend.

This is a held-out check of levels under a stationary assumption. It does not test
whether the model predicts changes over time. Sources were known during design,
and regional estimates overlap the training survey. No Kindact effects were fitted.
These checks do not validate buyer demand, withdrawal rates, cooperation or sustainability.

## Repeat with local observations

From the simulation folder, run the following command.

```bash
mkdir -p results
./run.sh python scripts/calibrate_community.py > results/calibration.csv
```

Use `--observations my_rates.csv` for aggregate observations. Provide distinct source
labels, an existing profile, rates from 0 to 1 and at least one rate per row.
Leave missing rates blank. Keep later periods or comparison sites in the test split.
The program fits only training rows and prints one row per available measure.
Use the same survey windows and collect denominators. Each source and measure has
equal weight, regardless of sample size. Here is the format using the two national rows.

```csv
split,source,profile,formal_year,informal_4weeks
train,Australia 2025,suburban,0.23,0.30
test,Australia 2026,suburban,0.23,0.32
```
