from dataclasses import dataclass
from enum import Enum


class AgentType(Enum):
    CONTRIBUTOR = "contributor"
    MERCHANT = "merchant"
    SPECULATOR = "speculator"
    IMPACT_BUYER = "impact_buyer"
    FRAUDSTER = "fraudster"
    PANICKER = "panicker"


class Phase(Enum):
    BOOTSTRAP = "bootstrap"
    GROWTH = "growth"
    MATURITY = "maturity"


@dataclass(slots=True)
class Agent:
    id: int
    agent_type: AgentType
    balance: float = 0.0
    confidence: float = 0.5
    panic_threshold: float = 0.2
    is_panicking: bool = False
    months_holding: int = 0
    total_earned: float = 0.0  # CC rewards, including successful fraud attempts
    total_redeemed: float = 0.0
    intrinsic_motivation: float = 0.5
    acceptance_willingness: float = 0.5
    activity_level: float = 1.0
    months_dormant: int = 0
    # Speculator traits: expected months they plan to hold (drives sensitivity
    # to demurrage) and risk tolerance (lower → demands a bigger return margin
    # before buying, exits faster). Heterogeneity makes them enter/exit at
    # different exchange rates instead of all flipping at one fixed threshold.
    holding_horizon: float = 6.0
    risk_tolerance: float = 0.5
    # Retired wallets still decay and any outstanding claims remain payable.
    exited: bool = False
    fiat_spent: float = 0.0  # Lifetime speculator purchases from reserve (USD)
    fiat_redeemed: float = 0.0
    first_work_month: int = 0
    response_rank: float = .99
    reward_scale: float = 1.
    experience: float = 0.
    cash_preference: float = .5


@dataclass(slots=True, frozen=True)
class Hypercert:
    """One verified work item. A sale replaces this record in the new snapshot."""
    id: int
    value_estimate: float
    created_at: int
    sold: bool = False
    sale_price: float = 0.0
    work_id: int | None = None
    implementer_id: int | None = None
    sold_at: int | None = None
    channel: str | None = None
    buyer_id: int | None = None
    sale_cc: float = 0.0

    def __deepcopy__(self, memo):
        # Immutable fields allow cadCAD snapshots to share unsold records.
        return self
