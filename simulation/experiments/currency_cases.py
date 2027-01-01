"""User-editable experiments. Events replace settings for inclusive 1-based months."""

import json
from dataclasses import dataclass, fields, replace


@dataclass(frozen=True)
class Settings:
    reserve: float = 100_000
    supply: float = 500_000
    people: float = 2500
    target: float = 1_000_000
    gate: float = 100_000
    floor: float = 0.05
    cap: float = 0.01
    premium: float = 0.03
    decay: float = 0.01
    reward: float = 100
    reward_growth: float = 0
    work: float = 0.13
    verification_slots: float = 450
    attempt_rate: float = 0.035
    miss: float = 0.10
    intrinsic: float = 0.64
    recruitment: float = 0.032
    churn: float = 0.015
    merchants: float = 0.75
    repeat_spend: float = 0.085
    paid_access: float = 0.05
    tx_fee: float = 0.003
    cc_cert_rate: float = 0.003
    budget: float = 6_000
    bids: float = 45
    cert_price: float = 150
    capital: float = 30_000
    subscription: float = 1_500
    cash_need: float = 0.035
    rush: float = 0
    spec_exit: float = 0
    trust: float = 1
    match: float = 0
    loss: float = 0
    outage: float = 0
    seasonality: float = 0.05


@dataclass(frozen=True)
class Case:
    scenario: str
    group: str
    description: str
    base: Settings
    events: tuple = ()

    def at(self, month):
        p = self.base
        for start, end, overrides in self.events:
            if start <= month <= end:
                p = replace(p, **overrides)
        return p

    def row(self):
        return dict(
            scenario=self.scenario,
            group=self.group,
            description=self.description,
            **vars(self.base),
            events=json.dumps(self.events, separators=(",", ":")),
        )


def event(start, end=9999, **kw):
    if start < 1 or end < start or not kw or set(kw) - {f.name for f in fields(Settings)}:
        raise ValueError(f"Bad event {start}..{end}: {kw}")
    if {"reserve", "supply", "people", "capital"} & set(kw):
        raise ValueError("Opening balance cannot be reset")
    return start, end, kw


def case(name, group, description, *events, **kw):
    return Case(name, group, description, Settings(**kw), events)


SMALL = {
    "people": 200,
    "supply": 0,
    "reserve": 0,
    "work": 0.32,
    "verification_slots": 75,
    "budget": 0,
    "bids": 0,
    "subscription": 0,
    "capital": 0,
}
MATURE = {
    "people": 10_000,
    "reserve": 1_000_000,
    "supply": 1_500_000,
    "verification_slots": 1_600,
    "budget": 42_000,
    "bids": 350,
    "capital": 120_000,
    "subscription": 6000,
}
EXIT = event(13, budget=0, bids=0)
PANIC = event(13, 13, rush=0.75)
FRAUD = event(10, 18, attempt_rate=0.65, miss=0.6, trust=0.65)
BUST = event(7, 9, spec_exit=1, subscription=0, trust=0.70)
RUN_NOW = event(1, 1, rush=0.9)
CASES = [
    case("baseline", "Reference", "2,500 active participants, $100k reserve, 500k CC. No scheduled shock."),
    case("cold_start", "Launch", "200 active participants, no balances, no external cash buyers.", **SMALL),
    case(
        "tiny_start",
        "Launch",
        "50 participants, weak recruitment, no cash buyers.",
        **(SMALL | {"people": 50, "recruitment": 0.01}),
    ),
    case(
        "cold_sponsor",
        "Launch",
        "Zero balances. A sponsor begins buying up to $1,200/month in month 7.",
        event(7, budget=1200, bids=10),
        **SMALL,
    ),
    case(
        "cold_grant",
        "Launch",
        "A $12k seed reserve, no recurring buyer. No tokens at launch.",
        **(SMALL | {"reserve": 12_000}),
    ),
    case(
        "cold_mvp",
        "Launch",
        "Recognition only. No conversion throughout. Sponsor from month 7.",
        event(7, budget=1200, bids=10),
        gate=1e12,
        **SMALL,
    ),
    case(
        "near_gate",
        "Launch",
        "Marginal scale. A rush can push supply back below 100k.",
        RUN_NOW,
        supply=111_000,
        reserve=25_000,
        people=650,
        work=0.07,
        budget=900,
        bids=9,
        subscription=0,
    ),
    case(
        "below_floor",
        "Launch",
        "Opening backing is $0.04 per CC. Test reopening with normal sales.",
        reserve=20_000,
    ),
    case(
        "no_buyers",
        "Buyers",
        "No fiat certificate sales or subscriptions. Ordinary cash demand.",
        budget=0,
        subscription=0,
    ),
    case(
        "honest_dilution",
        "Buyers",
        "Real work only. No fresh cash, no requests, no fraud or certificate purchases.",
        budget=0,
        subscription=0,
        attempt_rate=0,
        cash_need=0,
        cc_cert_rate=0,
    ),
    case(
        "buyer_exit",
        "Buyers",
        "All external certificate buyers exit in month 13. Subscriptions remain.",
        EXIT,
    ),
    case(
        "anchor_exit",
        "Buyers",
        "Loss of an anchor buyer reduces budget and bids by 80% in month 13.",
        event(13, budget=1200, bids=9),
    ),
    case(
        "funding_gap",
        "Buyers",
        "Grant renewal delay. No external certificate receipts in months 10–18.",
        event(10, 18, budget=0),
    ),
    case(
        "price_crash",
        "Buyers",
        "Certificate value drops 80% in month 10 with bid volume unchanged.",
        event(10, cert_price=30),
    ),
    case(
        "strong_buyers",
        "Buyers",
        "Standing $24k monthly purchasing budget and 180 potential bids.",
        budget=24_000,
        bids=180,
    ),
    case(
        "quarterly",
        "Buyers",
        "Same nominal annual budget in quarterly batches, with variable demand.",
        *(event(i, i, budget=18_000, bids=135) for i in range(3, 121, 3)),
        budget=0,
        bids=0,
    ),
    case(
        "no_merchants",
        "Community",
        "No local businesses accept CC. Access and certificate burns remain.",
        merchants=0,
    ),
    case(
        "local_loop",
        "Community",
        "Dense acceptance and repeat spending, low cash needs.",
        merchants=1,
        repeat_spend=0.25,
        cash_need=0.014,
    ),
    case(
        "high_costs",
        "Community",
        "Household costs rise. More exits, higher cash needs from month 7.",
        event(7, cash_need=0.12, intrinsic=0.4, churn=0.035),
    ),
    case(
        "burnout",
        "Community",
        "Recruitment falls and monthly base attrition rises from month 7.",
        event(7, recruitment=0.006, churn=0.065, intrinsic=0.43),
    ),
    case("summer_slowdown", "Community", "Strong seasonality in work volume each year.", seasonality=0.6),
    case(
        "rapid_growth",
        "Community",
        "New members outpace buyer budgets as verification capacity expands.",
        recruitment=0.081,
        verification_slots=3000,
    ),
    case(
        "review_backlog",
        "Integrity",
        "Only 110 packages can be checked each month. Excess work is turned away.",
        verification_slots=110,
    ),
    case(
        "fraud_wave",
        "Integrity",
        "Coordinated fabrication, low detection and a trust shock in months 10–18.",
        FRAUD,
    ),
    case(
        "audited_wave",
        "Integrity",
        "Same attack, stronger checks catch 98%, slots fall to 300.",
        event(10, 18, attempt_rate=0.65, miss=0.02, trust=0.65, verification_slots=300),
    ),
    case(
        "governance_capture",
        "Integrity",
        "Payout rises 5% each month while the external budget is fixed.",
        reward_growth=0.05,
    ),
    case(
        "reward_jump",
        "Integrity",
        "The community votes to double each reward in month 10.",
        event(10, reward=200),
    ),
    case(
        "bank_run",
        "Liquidity",
        "In month 13 holders request 75% of free balances in addition to routine demand.",
        PANIC,
    ),
    case(
        "repeat_runs",
        "Liquidity",
        "Three 60% cash calls in months 8, 14 and 20.",
        *(event(i, i, rush=0.6) for i in (8, 14, 20)),
    ),
    case(
        "long_panic",
        "Liquidity",
        "Repeated calls on 35% of remaining free balances in months 9–14.",
        event(9, 14, rush=0.35, trust=0.65),
    ),
    case(
        "no_speculation",
        "Liquidity",
        "No new speculative subscriptions, original holders still exist.",
        subscription=0,
    ),
    case(
        "spec_bust",
        "Liquidity",
        "Large finite capital pool, then subscribers sell in months 7–9.",
        BUST,
        subscription=20_000,
        capital=100_000,
    ),
    case(
        "outage",
        "Liquidity",
        "Three-month exchange outage from month 10. Intentions continue to queue.",
        event(10, 12, outage=1),
    ),
    case("asset_loss", "Liquidity", "A one-off 50% reserve write-down in month 13.", event(13, 13, loss=0.5)),
    case("maturity", "Scale", "At the $1M target with 1.5M CC. Routine flows only.", **MATURE),
    case(
        "maturity_run", "Scale", "At the $1M target with 1.5M CC. Immediate 90% cash call.", RUN_NOW, **MATURE
    ),
    case(
        "thin_maturity",
        "Scale",
        "At the same $1M target with 10M CC. Immediate 90% cash call.",
        RUN_NOW,
        **(MATURE | {"supply": 10_000_000}),
    ),
    case("surplus", "Scale", "Over-backed opening state, $750k reserve and 500k CC.", reserve=750_000),
    case("zero_decay", "Rules", "No demurrage on any balance.", decay=0),
    case("high_decay", "Rules", "3% monthly demurrage including queued CC.", decay=0.03),
    case(
        "no_fees",
        "Rules",
        "No access, transfer or CC certificate burns.",
        paid_access=0,
        tx_fee=0,
        cc_cert_rate=0,
    ),
    case("slow_cap", "Rules", "A 75% run with daily payout limited to 0.25% of reserve.", PANIC, cap=0.0025),
    case("fast_cap", "Rules", "A 75% run with daily payout limited to 2% of reserve.", PANIC, cap=0.02),
    case(
        "matched_issuance",
        "Rules",
        "New work CC capped at prior-month fiat certificate receipts divided by $0.20.",
        match=0.2,
    ),
    case(
        "matched_exit", "Rules", "Prior receipts cap with complete buyer exit in month 13.", EXIT, match=0.2
    ),
    case(
        "compound",
        "Combined",
        "Fabrication in months 10–18, a 75% cash call and permanent buyer exit in month 13.",
        FRAUD,
        PANIC,
        EXIT,
    ),
    case(
        "recovery",
        "Combined",
        "Same attack and run, replacement buyers from month 19 at double budget and bids.",
        FRAUD,
        PANIC,
        event(13, 18, budget=0),
        event(19, budget=12_000, bids=90),
    ),
    case(
        "recession",
        "Combined",
        "From month 7, tighter household budgets, half the bids and scarce local spending.",
        event(
            7,
            churn=0.036,
            intrinsic=0.5,
            cash_need=0.09,
            budget=3000,
            bids=22.5,
            merchants=0.25,
            subscription=0,
        ),
    ),
]
