"""Primary Hypercert sales and optional one-year access renewals per community."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Sales:
    due: int = 0
    repeat: int = 0
    sold: int = 0
    gross: float = 0.
    net: float = 0.


class BuyerMarket:
    """Each paid sale consumes one certificate from opening stock, including renewals."""

    def __init__(self, settings):
        self.settings = settings
        self.due = {}
        self.rng = np.random.default_rng([settings.seed, 3681])

    def sell(self, month, stock, funded):
        s = self.settings
        due = self.due.pop(month, 0)
        if not funded or month < s.sales_start_month or not s.price:
            # A missed renewal lapses, including during outages or funding loss.
            return Sales(due=due)
        slots = int(s.external_budget / s.price)
        shared = s.renewal_budget == 'shared'
        repeat = min(due, stock, slots if shared else stock)
        # Preserve the original monthly demand stream for first purchases.
        buyers = np.random.default_rng([s.seed, month, 912])
        interested = buyers.binomial(stock - repeat, s.sale_probability)
        first = min(interested, slots - repeat if shared else slots)
        sold = first + repeat
        if month >= s.rights_start_month and s.renewal_rate:
            if s.renewal_mode == 'loyal':
                # Only first-time buyers draw for membership in the returning cohort.
                returning = repeat + self.rng.binomial(first, s.renewal_rate)
            else:
                returning = self.rng.binomial(sold, s.renewal_rate)
            self.due[month + 12] = returning
        gross = s.price * sold
        return Sales(due, repeat, sold, gross, gross * (1 - s.provider_share))
