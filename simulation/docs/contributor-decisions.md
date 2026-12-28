# Why would someone do another task?

“Normal” here means the comparison settings we chose. There is no measured Kindact norm.
The dashboard opens with 50 members and an empty reserve in **bootstrap**. For the
[comparison table](work-sensitivity.csv) we instead use **funded_reference**, with
250,000 CC and USD 50,000 already in circulation and reserve respectively. This lets
us vary cash access from the first month. Both use a starting reward of 50 CC.

## What the evidence supports

| Evidence | Decision in the simulator | Limit |
|---|---|---|
| [Gneezy & Rustichini, Pay Enough or Don’t Pay at All](https://rady.ucsd.edu/_files/faculty-research/uri-gneezy/pay-enough.pdf) found less collected under a small payment than under unpaid fundraising. | Some contributors can lose motivation when a token payment is offered. | Fundraising amounts and task acceptance are different outcomes. |
| [Lacetera, Macis & Slonim, Rewarding Altruism?](https://www.nber.org/papers/w17636) found rewards could raise blood donations, with shifts across locations and time. | Others respond positively to usable rewards. Allow a neutral group too. | The simulator counts Kindact work only. It cannot tell whether volunteers moved work from elsewhere. |
| [University of York, Broadway Skills Exchange](https://www.york.ac.uk/media/chp/documents/2014/Broadway%20Time%20Bank%20Final%20Report%201%20May%202014.pdf#page=66) describes difficulties finding useful ways to spend credits. | Vary merchant access independently of cash access and suitable work. | Aggregate capacity approximates usefulness. It misses individual needs and geography. |
| [Predictors of turnover amongst volunteers](https://doi.org/10.1002/job.2729), a review of 117 studies, links satisfaction and engagement with staying. | Compare poor, neutral and supportive experiences after completed work. | These are associations. The assumed size and duration of the effect are unmeasured. |

**Every number below is a sensitivity setting.** The studies motivate possible directions.
None supplied Kindact percentages, a conversion to CC or the shape of the response curve.

The [cash-out and activity guide](legacy-behaviour.md) explains the withdrawal
policies, controls and diagnostic columns in the Economy workspace.

## How to read one month

1. Eligible contributors and non-panicking members of the panicker group draw potential
   tasks at the activity-adjusted, saturation-dependent rate. Each fits independently
   with probability 0.8 by default. These are individual opportunities, so two people
   never compete for the same task. Acceptance implies verified completion that month.
2. A person's initial motivation comes from the existing population model. Each month
   retains 80% of prior experience. Working adds up to 0.05 or subtracts up to 0.05
   from future motivation, depending on support from 1 to 0. The midpoint is neutral.
   A missed offer leaves that experience term unchanged apart from decay.
   Motivation is bounded between zero and one. The separate activity equation still
   distinguishes a month with verified work from a month without it.
3. Estimated usefulness combines active merchant capacity per worker and the opening
   cash quote, discounted for the monthly cap and outstanding queue. Both estimates
   are bounded by one. A personal cash preference weights the two routes.
   The estimate is made before clearing. It does not promise a successful sale.
   Workers request up to 5% of free CC under the default policy, subject to the same queue
   and limits as everyone else. Current earnings only become spendable next month.
4. Multiply the reward by usefulness to get value V. Each wallet has a stable
   half-response threshold H drawn log-uniformly from half to twice the reference
   (25–100 for a 50 CC reference). Financial incentive I equals V / (H + V).
   For people sensitive to token payments, a positive nominal reward reduces motivation
   M by a relative 25% × (1 − I). For both responsive groups the final probability is
   M + (1 − M) × confidence × I, using adjusted M. Neutral workers use M alone.
   Other economic feedbacks can still affect all groups.
5. The follow-up cohort includes everyone first working in the previous month, even
   if they later left. Count each person once. No feasible offer includes inactivity
   and exits. Declined means offered at least one feasible task but completed none.
   Multiple completions in the opening month do not count as a return. A final-month
   newcomer has no follow-up yet. For 8 returns among 20 people with 12 offered,
   overall return is 40%, return among those offered is 66.7%, 8 lacked an offer
   and 4 declined. With zero offers the second rate is undefined.

## Always compare a range

Run `python scripts/compare_work.py > docs/work-sensitivity.csv` from simulation.
Each row combines 20 draws over 12 months starting at seed 42. The responsive,
mixed and sceptical populations use respectively 5%, 25% and 60% susceptible to
discouragement, with 15%, 25% and 30% neutral. The remainder respond positively.
Mixed is the dashboard default. Test the same cases across all three profiles.
Task percentiles describe variation between simulated draws, not statistical
confidence in a real-world effect. Counts pool all draws. Divide returned by
followed or by offered. The populations can diverge after opening decisions.

The token case pays 5 CC and double pays 100 CC. Half fit changes 0.8 to 0.4.
Low and high support use 0.1 and 0.9. No merchants sets merchant capacity to zero
while keeping the population. Never offered removes the withdrawal market.
Neither also removes merchant capacity. Conditional blocked and promised blocked
hold the daily cap at zero under two different sets of expectations. Old reference
and old blocked reproduce the previous rules. Access fees remain, and the funded preset has no CC credential
bids. The separate disable-purchases switch concerns credential buyers and speculators.
Closing cash-outs can also change the queue, confidence and panic, so differences
are system outcomes, not isolated estimates of willingness.

Use work model 0 and cash-out policy 0 to replay the earliest completion rule.
Saved results from before the offer model restore both settings to zero. Later
snapshots with offer counts but no cash-out policy restore only policy 0. To calibrate model 1, record offers, feasibility, refusals, completed
work, useful spending, payout delays and follow-up time separately. Compare the
resulting rates with a later group before using them to plan a rollout.
