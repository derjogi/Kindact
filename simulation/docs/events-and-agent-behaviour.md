# How the simulation works

The [requirements](../../Kindact_PRD.md) and [economic proposal](../../Kindact_Economics.md) describe the intended currency. This implementation uses the circulating supply interpretation of the 100,000 CC threshold, the 5% backing example and a daily cap of 1% of available cash. These are choices about what to test. Buyer behaviour, confidence and network growth need field data.

## Follow one wallet

Suppose a member holds 1,000 CC, including 200 CC already requested for withdrawal. A 1% monthly balance reduction leaves 990 CC. Of these, 198 CC are locked and 792 CC are free. The lock is part of the 990. The member cannot spend it again. If half of all claims clear, 99 CC leave this wallet and 99 CC stay locked. The wallet now contains 891 CC before other transactions. The cash received depends on the daily prices.

## What happens in one month

1. Apply scheduled events to that month's starting parameters. A conditional event fires once per draw. Use the opening balance sheet for participation, purchase quotes and the threshold for **new** requests. A previously locked request survives a move below the threshold.
2. Reduce opening wallets by the monthly decay rate, including inactive wallets and claims. Reserve existing claims. Deduct access fees and gather new withdrawal requests from free balances. The exit and whale scenarios use actual holdings. A confidence shock selects active members without replacement, makes them request free CC immediately and reduces confidence to 30% of its former level before the monthly update.
3. Match merchants with funded customers. A merchant gets what a customer pays less any transaction fee. Sell eligible existing Hypercerts at most once. Subtract any CC spent on credentials. Fees and CC purchases of credentials destroy CC.
4. Run 30 daily settlement windows by default. Each morning check today's supply after burns and earlier payouts, cash, backing and the daily limit. Cash purchased or earned this month becomes available after settlement. For each day with unmet demand pay at most 1% of that morning's reserve. Cancel the corresponding CC and recompute the next morning's conditions. An eligible day may end below a threshold. The next day then pauses.
5. Apply the same fill fraction and average cash price to every claim. All claims enter together. Unpaid amounts stay in their owners' wallets, retaining the earliest request month. New and old claims share the pool. There is no expiry or seniority.
6. Book cash from CC purchases and cash sales of Hypercerts. Issue paid-for CC and work rewards. Only verified work creates inventory for future sale. Update the price, participation and membership. Arrivals first act next month.

**Cash price.** Divide reserve cash by outstanding CC to get backing. The proposed price is backing plus the gap to $1 multiplied by the square of the funded fraction of the $1 million target, capped at a funded fraction of one. At $100,000 and 500,000 CC, backing is $0.20 and the price is $0.208. New CC buyers pay an additional 3% by default. A displayed price does not guarantee that withdrawals are open. At zero supply the displayed price and backing are set to zero.

**Daily limit.** With $50,000, the first day can release $500. The next can release $495 if the first pays in full. With enough demand and no pauses, 30 days can release $50,000 × (1 − 0.99³⁰), about $13,015. The limit is measured in dollars. Divide by the daily price to get the CC settled.

## What the people represent

| Role | Model assumption |
| --- | --- |
| Contributor | Receives potential tasks, filters for fit and decides using motivation and usable rewards. Can buy, bid or request cash. |
| Merchant | Requests 10–40% of free CC when eligible. Each can receive one funded transfer per month. Offer size varies with activity and willingness. |
| Speculator | Weighs a possible move toward $1 against the premium, holding period, decay, risk and the monthly opportunity cost of 0.33%. Size depends on liquidity, confidence and a lifetime spending budget of $1,000. May sell near par. |
| Impact buyer | Can bid for a Hypercert, a record of verified work. |
| Fraudster | May collect rewards if detection fails. Creates no saleable credential. |
| Panicker | Can work and spend. Confidence gravitates to a lower level and holding offers less reassurance. |

All active types can panic. No withdrawal demand gives no signal. Otherwise [cash-out expectations](legacy-behaviour.md), personal exposure and second-hand reports shape the effect of settlement. Price changes, holding time and prior confidence also matter. Activity below 0.1 for three months retires a member. Retired wallets keep decaying and pending claims can settle. A normal retirement does not request all remaining funds. New arrivals follow the interpolated mix in the population file. Growth averages 15 arrivals a month by default.

See [contributor decisions](contributor-decisions.md) for evidence, assumptions, retention denominators and historical replay.

**Work and fraud.** The default reward is 50 CC per item. One verified work item creates one credential regardless of pay. Work volume falls as outstanding interests are assumed to be satisfied. Optional reward pressure raises future rewards, with a brake based on the distance of the price below $1, weighted by awareness of shared dilution. Turning this on is a hypothetical incentive experiment. It does not simulate a vote.

**Cash buyers.** External bids start after five months by default. Expected bids rise with participating members and past sales. One community bid per month can occur earlier. Both cash channels share a $25,000 monthly ceiling. Prices vary around a reference rising from $100 toward $2,000 with time and sales. A community bid can optionally pay in CC at the opening quote if its wallet can afford it. That burns CC and brings in no cash. An unsold credential contributes zero cash. The community and market demand controls are separate.

## Which comparison to use

| Scenario | Opening balance sheet and change |
| --- | --- |
| bootstrap | Empty wallets, no reserve, no scheduled shock. |
| funded_reference | 250,000 CC equally distributed, $50,000 cash, no scheduled shock. |
| bank_run | Funded. Shock 70% at first open month or month 20 if still closed. |
| hypercert_crash | Funded. Months 12–17 cap external demand at 0.01 and switch off community buyers. Restore month 18. |
| fraud_wave | Empty. Detection falls to 50% in months 8–13. |
| stagnation | Empty. No arrivals and 30% of usual base work in months 15–23. |
| whale_dump | Funded. In month 16 concentrate up to 15% of post-decay supply in one wallet using free holdings, then request payment. |
| exit_wave | Funded. In month 10 retire 20% of members, requesting free balances if eligible. |
| cc_inflation | Empty. Increase rewards by 10% compounded in months 3–14. Reset month 15. |
| no_buyers | Funded. Disable both credential channels and speculative deposits. Local spending continues. |
| buyer_exit | Funded. Both credential channels cease in month 13. Speculative deposits can continue. |
| below_floor | 250,000 CC and $10,000 cash. Only four cents back each CC at the start. |
| near_gate | 111,000 CC and $25,000. Shock 90% in month 1. |
| maturity_run | 1.5 million CC and $1 million. Shock 90% in month 1. |
| compound | Funded. Triple arrivals in months 3–6, 40% detection in months 8–15, no credential buyers from month 12 and a 75% shock in month 13. |

For a custom comparison to the last two month-one runs, use funded_reference with the same opening supply and reserve as the selected stress. Keep the population and seed fixed. The same seed gives the same start. Different decisions can change which random values are consumed later.

## How to read the output

- The chart lines are monthly medians. Shading spans the 10th to 90th percentiles. The histogram, member mix, prices and downloadable ledger refer to the selected draw. Opening counts include current panic. Closing counts include arrivals and remove exits.
- Closing CC equal opening CC plus work, undetected fraud and paid purchases, less decay, fees, CC spent on credentials and settled CC. Summed wallets include exits. Pending CC are a subset.
- Closing dollars equal opening dollars plus external and community cash sales and speculative deposits, less daily payouts. A larger reserve can coexist with a long queue.
- Closing pending CC equal opening pending CC plus new requests less decay on prior claims and settlements. Summing desired redemptions across months would count unpaid requests again.
- Each month checks wallets, net issuance, reserve movements, inventory and the queue. The original [feedback](../simulation-feedback.md) still raises open empirical questions. Local demand for real goods, social links, independent funding commitments, governance, and effects of public fraud revelations are outside this model. Use multiple seeds and compare no-buyer and no-growth cases before drawing conclusions.
