# A community before, during and after Kindact

Use the community comparison to ask two separate questions. What changes if people
can coordinate through a platform? What else changes if that platform adds CC,
merchant spending, cash access and associated costs? Compare all three arms on
the same time horizon, population, seeds, profile and external shocks.

For example, consider 100 resolved needs under ordinary arrangements, 115 with
coordination and 118 with Kindact. The simulated gain over ordinary arrangements
is 18. The incremental gain over coordination is three. If Kindact processed 40
tasks, counting all 40 as additional would be misleading. These numbers illustrate
the arithmetic. Calculate each difference within each draw, then summarise across
draws. Check whether hours of formal, informal and paid work moved elsewhere.
The simulation permits negative differences for all social outcomes.

## Starting communities

The seven profiles in [community.py](../src/kindact_sim/community.py) represent
hypotheses about living conditions. They do not describe specific places or
classify individuals by their background. The formal and informal columns are the
probabilities of having access to an organisation or being available to help a
neighbour, before applying calibration scales. Actual participation requires work.

| Profile | Median monthly USD | Median flexible hours | Starting tie strength | Monthly request probability | Formal | Informal |
|---|---:|---:|---:|---:|---:|---:|
| Urban | 3,900 | 9 | .32 | .39 | .26 | .37 |
| Suburban | 3,500 | 13 | .52 | .43 | .30 | .45 |
| Rural | 2,850 | 15 | .71 | .48 | .38 | .55 |
| Disadvantaged | 1,700 | 10 | .48 | .62 | .25 | .48 |
| Affluent | 6,600 | 7 | .45 | .32 | .31 | .36 |
| Cooperative | 3,200 | 18 | .80 | .44 | .54 | .72 |
| Crisis | 2,300 | 8 | .39 | .78 | .23 | .42 |

One simulated adult holds one wallet. Pairs share requests and a service budget.
An odd final adult lives alone. Individual income and time are lognormally
distributed. Flexible time is clipped to 1–65 hours before temporary constraints.
Lower income means greater need for cash and greater fee sensitivity. A temporary
busy period reduces time by 75%. The chance of entering one is 7% each month
and the chance of remaining busy is 70%. A recession reduces income by 25% and
raises request probability by 18%. A disaster cuts time by 35%, raises request
probability by 80% and adds urgency. These are adjustable modelling assumptions
in the source. Income, household size and the resident roster otherwise remain
fixed. Membership can change even while population is fixed.

## How work is allocated

Each household can generate one new request per month. Each request draws an
urgency multiplier between 0.7 and 1.3 before disaster effects. A repeat report
of an open need merges with that case. Durable work can prevent later requests.

| Service | Share | Hours | Minimum skill | Deadline in months | Benefit months including completion | Value weight |
|---|---:|---:|---:|---:|---:|---:|
| Delivery | 38% | 1 | .05 | 1 | 1 | 1 |
| Repair | 28% | 3 | .40 | 2 | 3 | 2 |
| Teaching | 21% | 5 | .45 | 3 | 6 | 3 |
| Maintenance | 13% | 8 | .60 | 3 | 12 | 4 |

1. Active households offer work on the platform first. Candidate providers must
   be active, meet the skill and time thresholds, live outside that household
   and pass the task-fit draw. Local matching searches nearby resident IDs,
   while global matching draws across the whole population.
2. Open requests continue through informal contacts, organised volunteering and
   paid services in that order. Each channel draws one candidate per request.
   A worker can take one scheduled task per channel per month, subject to the
   same remaining hours. Conflicting offers prioritise urgency, waiting time,
   a random tie-break and, for strategic platform workers, CC per hour.
3. Paid work requires an affordable quote at USD 25 per hour. A household can
   purchase one service monthly with a budget of 6% of income less membership
   fees. Successful paid services appear as paid_services_usd. Household USD
   earnings and expenses do not carry into a national economic model.
4. An accepted attempt consumes hours even when unsuccessful. Completion depends
   on skill and exhaustion. An unsuccessful attempt can be retried in another
   channel or next month before the deadline. Workers learn from successes.
   Teaching also develops a recipient's skills.
5. Residents can spend another half hour checking in or doing a small errand for
   an outside contact. The opportunity rate conditional on informal eligibility
   defaults to 60% per month. Short help requires remaining time, affects ties
   and reciprocity, and counts towards informal hours. It creates no claim,
   ticket or weighted benefit. Compare short_help_blocked across arms to inspect
   capacity pressure, bearing in mind contacts can diverge.

The order gives platform work first consideration, which can increase measured
displacement. There is no exhaustive search for the best provider. Treat results
as conditional on these matching assumptions. Paired arms share random inputs for
originating needs, initial people, life constraints and candidate draws through
separate random streams per month and channel. Learned skills, available time,
networks and actual outcomes may diverge.

## Motivation, relationships and controls

- Each worker has individual motivation and skill draws. The mixed population
  assigns a stable, equally likely economic, intrinsic, crowding or reciprocity
  response. Select each theory separately to test reliance on that assumption.
  Economic incentives saturate with expected usable CC per hour. Workers with
  higher cash need reach half response at lower usable pay. Under crowding, a
  positive token payment may reduce intrinsic motivation by up to 35%. Intrinsic
  responders disregard pay in their task decision. Reciprocity responds to help
  received by their household. Membership, confidence and other feedback still
  operate in every theory.
- A successful platform contribution builds recognition even at zero pay.
  Burnout accumulates with hours as a fraction of available time and recovers
  by 20% each month. Support after platform work reduces the burden. These
  mechanisms are [informed by earlier motivation research](contributor-decisions.md)
  but their coefficients and the mixture are illustrative.
- Four contact slots represent the household, nearby residents and a bridge to
  the wider community. A successful provider can become a future contact.
  Receipts of help increase reciprocity. Helping and being helped reinforce ties,
  while expired needs weaken them. Peer adoption, outlook, personal motivation,
  inactivity, burnout and past membership influence joining, leaving and returning.
  Founders face the same fee screen as later entrants. Outages suspend membership
  and preserve it for reassessment on reopening. Permanent withdrawal leaves the
  existing community channels, ties, skills and durable services in place.
- Rewards can be flat, proportional to hours relative to three hours, weighted
  for skill scarcity, or tied to estimated urgency and value. The latter is a
  proxy at offer time. Realised quality affects benefit separately. Equal
  governance applies the quoted rule, weighted governance favours higher CC
  balances, and capture favours strategic actors and reduces fraud detection.
  These are stress tests of influence, without elections or individual votes.
- Strategic actors can submit a split claim after genuine work or a sham claim
  without work. Detection removes reputation and blocks the false payment.
  Undetected fraud can issue CC, but cannot resolve a need, earn a genuine
  certificate or count as a return. A genuine zero-CC completion can still be
  certified. Check the dependence of revenue on sales of those certificates.

## Reading the numbers

- **Need accounting.** Opening unmet plus needs_created equals resolved plus
  avoided plus coalesced plus expired plus closing unmet. Sum flows across
  months and take the last unmet balance. Expired needs leave the queue.
- **Benefit.** Each service contributes its value weight times urgency times
  quality divided by benefit duration in every covered month. A service near
  the end of the run may still have future benefits. Compare benefit with raw
  completions and avoided requests. These units are neither USD nor a welfare
  score. recipient_benefit_low_income uses household mean baseline income below
  USD 2,400 per adult. It differs from the bottom quintile used for wallet statistics.
- **Time and harm.** help_hours includes formal, informal, paid and platform
  attempts. volunteer_hours counts formal and informal hours outside the
  platform. harmed counts residents whose household experienced an expired
  request or whose burnout exceeded 0.7 that month. active_ties counts residents
  with tie strength above 0.5. Neither measure diagnoses individual wellbeing.
- **Return.** follow_up counts first-time successful platform workers from the
  previous month. no_offer includes inactive workers. offered splits into
  declined, unfinished and returned. Report returned divided by both follow_up
  and offered, leaving zero denominators undefined. returns tracks rejoining
  members separately. formal_participation and informal_participation count
  unique helpers cumulatively since the start, as shares of all residents.
  For a monthly benchmark use the monthly indicator rather than this cumulative
  series. The [calibration rows](community-calibration.csv) specify the window
  for each survey benchmark.

For a real pilot, record the path each request would otherwise have taken,
independent assessments of quality, time actually spent, unsuccessful attempts,
recipients' outcomes and continued help outside the platform. Survey participation
rates can constrain access assumptions. They cannot establish the currency's
causal effect, merchant usefulness, reserve viability or the value weights.
