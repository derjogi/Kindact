# Separating cash access from a failed promise

These settings apply to the **Economy** workspace and its cadCAD draw logs.
The separate Community comparisons workspace runs paired communities. Its
outcomes and rates use a different model and different denominators.

## Compare four cash-out policies

| Policy | Modelled situation | Requests and confidence |
|---|---|---|
| 0 | Historical replay | All wallets react to the same payment fraction. Positive earnings determine activity credit. |
| 1 | No cash-out facility | No new claims, speculative purchases, bank runs or payouts. Confidence ignores cash-price and payout signals. |
| 2 | Conditional, the default | Workers request when open. Merchants, retiring claimants and panicking people may queue requests even when paused. Negative payout news carries a quarter of its previous weight before personal adjustments. |
| 3 | Promised once supply reaches the opening threshold | Workers can join the queue even during a withdrawal pause. Full payment meets expectations. Any shortfall disappoints. |

The old simulation conflated failed redemption with absence of the facility.
To compare them now, use policy 1, then set the daily limit to zero separately
with policies 2 and 3. A high reserve with large unpaid claims is not evidence
of successful cash service. Check the queue and work outcomes alongside cash.

Everyone receives a stable random preference between zero and one, scaled by
`cashout_reliance`. This weights the cash quote, the fraction workers request,
and the influence of price and payout news. Merchant usefulness receives the
complementary weight. An actual merchant purchase halves the buyer's exposure
to cash news that month. Claimants experience the common pro rata fill directly.
Others receive only `cashout_hearsay` of the payout signal, by default 15%.
No claims means no payout news. These are adjustable hypotheses, with a fixed
50% spending discount and 75% conditional shortfall discount for this model.
They are not estimates from Kindact users. This aggregate exercise has no
individual friendship graph.

## Check the source of a change

[The comparison data](work-sensitivity.csv) use the funded opening, 20 draws
and 12 months per case. In the mixed population the old model produced 16,278
tasks with cash available and 9,164 with withdrawals blocked. The new reference
produced 15,277. No facility produced 15,205, a conditional block produced
14,665 and a broken promise produced 13,281. These are totals across draws.
The low sensitivity in one setting and high sensitivity in another show why an
assumption about expectations can change the conclusion. Several mechanisms
change together between policy 0 and policy 2. They cannot isolate the effect of
a single coefficient. Work counts alone say nothing about quality or additionality.

Verified work now counts towards activity even for zero pay. Successful fraud
alone earns no activity credit. First-time workers enter follow-up one month later.
The `missed_*` columns split those with no suitable offer into six mutually
exclusive reasons, in this order when conditions overlap. A worker left,
panicked, participated in the whale event, saw only unsuitable opportunities,
was eligible but drew no task, or was inactive. The dashboard reports pooled
people. The comparison CSV includes selected reason totals and the median
closing queue in CC. The full monthly API retains all six counts in compact
and full runs. Saved draws from earlier versions keep their historical rules.
