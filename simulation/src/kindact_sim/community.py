"""A matched population's needs, work and social dynamics, independent of CC clearing.

All exogenous draws are keyed by seed, month, channel and resident/request slot.
Changing policy does not advance another channel's random stream.
"""
from typing import NamedTuple

import numpy as np


class Profile(NamedTuple):
    income: float   # median monthly USD per adult
    time: float     # median monthly flexible hours
    ties: float     # initial strength of local ties
    needs: float    # monthly probability of a request per household
    formal: float   # prior probability of access to an organisation
    informal: float  # prior probability of being available to help neighbours


PROFILES = {
    'urban': Profile(3900, 9, .32, .39, .26, .37),
    'suburban': Profile(3500, 13, .52, .43, .30, .45),
    'rural': Profile(2850, 15, .71, .48, .38, .55),
    'disadvantaged': Profile(1700, 10, .48, .62, .25, .48),
    'affluent': Profile(6600, 7, .45, .32, .31, .36),
    'cooperative': Profile(3200, 18, .80, .44, .54, .72),
    'crisis': Profile(2300, 8, .39, .78, .23, .42),
}

# Food delivery, repairs, teaching and maintenance respectively.
HOURS = np.array([1., 3., 5., 8.])
SKILL = np.array([.05, .4, .45, .6])
DURATION = np.array([1, 3, 6, 12])
DEADLINE = np.array([1, 2, 3, 3])
VALUE = np.array([1., 2., 3., 4.])
CHANNELS = ('informal', 'formal', 'paid', 'platform')


def _willingness(theory, ranks, intrinsic, value, nominal, reciprocity, need):
    """Probability conditional on a specific feasible offer."""
    if theory == 'mixed':
        # Mixture of economic, intrinsic, crowding and reciprocal responses.
        kind = (ranks * 4).astype(int)
    else:
        kind = ('economic', 'intrinsic', 'crowding', 'reciprocity').index(theory)
    incentive = value / (value + 12. - 8. * need)
    raised = intrinsic + (1 - intrinsic) * incentive
    reduced = intrinsic * (1 - .35 * (nominal > 0) * (1 - incentive))
    return np.choose(kind, [raised, intrinsic, reduced + (1 - reduced) * incentive,
                            np.clip(.55 * intrinsic + .6 * reciprocity, 0, 1)])


class Community:
    """One adult per wallet. Adjacent pairs share service needs and a USD budget."""

    def __init__(self, settings):
        self.s = settings
        n = settings.population
        p = PROFILES[settings.profile]
        rng = np.random.default_rng([settings.seed, 910])
        self.n = n
        self.ids = np.arange(n)
        self.house = self.ids // 2
        self.h = (n + 1) // 2
        self.income = rng.lognormal(np.log(p.income), .58, n)
        self.base_income = self.income.copy()
        self.cash_need = 2400 / (2400 + self.income)
        self.spending_need = rng.uniform(30, 190, n) * (.5 + self.cash_need)
        self.time = np.clip(rng.lognormal(np.log(p.time), .65, n), 1, 65)
        self.skill = rng.beta(2, 2, (n, 4))
        self.intrinsic = rng.beta(2, 2, n)
        self.ranks = rng.random(n)
        self.formal = rng.random(n) < min(1., p.formal * getattr(settings, 'formal_scale', 1.))
        self.informal = rng.random(n) < min(1., p.informal * getattr(settings, 'informal_scale', 1.))
        self.strategic = rng.random(n) < settings.strategic_share
        self.shop = rng.random(n) < settings.merchant_share
        self.burnout = np.zeros(n)
        self.busy = np.zeros(n, dtype=bool)
        self.reputation = np.zeros(n)
        self.reciprocity = np.zeros(n)
        self.ties = np.clip(rng.normal(p.ties, .15, n), 0, 1)
        # One household tie, two nearby adults, and one long-range bridge.
        self.peers = (self.ids[:, None] + np.array([1, -2, 2, 3])) % n
        self.peers[:, 0] = (self.ids ^ 1) % n
        self.peers[:, 3] = (self.ids + rng.integers(1, max(n, 2), n)) % n
        self.active = np.zeros(n, bool)
        self.ever = self.active.copy()
        self.first = np.zeros(n, int)
        self.idle = np.zeros(n, int)
        self.durable = np.zeros((self.h, 4), int)
        self.service = np.zeros((self.h, 4))
        # Three slots per household, one per month of maximum request lifetime.
        self.owner = np.tile(np.arange(self.h), 3)
        self.open = np.zeros(3 * self.h, bool)
        self.kind = np.zeros(3 * self.h, int)
        self.born = np.zeros(3 * self.h, int)
        self.urgency = np.zeros(3 * self.h)
        self.month = 0
        self.founders = self._founders()
        self.suspended = self.active.copy()
        self.formal_ever = np.zeros(n, bool)
        self.informal_ever = np.zeros(n, bool)
        self.platform_labor = np.zeros(n)

    def _friction(self):
        fee = self.s.access_fee if self.s.arm == 'kindact' else 0.
        multiplier = .02 * self.income / (fee + .02 * self.income)
        return (fee <= self.income * .08) * multiplier ** self.s.fee_deterrence

    def _founders(self):
        rng = np.random.default_rng([self.s.seed, 915, 1])
        return (self.s.arm != 'conventional') & (
            rng.random(self.n) < self.s.initial_adoption * self._friction())

    def _demand(self, month, shock):
        rng = np.random.default_rng([self.s.seed, 911, month])
        self.durable = np.maximum(0, self.durable - 1)
        p = PROFILES[self.s.profile]
        arrival = rng.random(self.h) < min(1., p.needs * (
            1.8 if shock == 'disaster' else 1.18 if shock == 'recession' else 1.))
        types = rng.choice(4, self.h, p=[.38, .28, .21, .13])
        prevented = arrival & (self.durable[np.arange(self.h), types] > 0)
        slots = np.arange(self.h) + (month % 3) * self.h
        if self.open[slots].any():
            raise ArithmeticError('Unexpired request overwritten')
        # Repeated reports for an already open need are one case, not two jobs.
        pending = (self.open & (self.kind == types[self.owner])).reshape(3, self.h).any(axis=0)
        duplicate = arrival & pending
        self.open[slots] = arrival & ~prevented & ~duplicate
        self.born[slots] = month
        self.kind[slots] = types
        self.urgency[slots] = rng.uniform(.7, 1.3, self.h) + .4 * (shock == 'disaster')
        return dict(needs_created=int(arrival.sum()), avoided=int(prevented.sum()),
                    coalesced=int(duplicate.sum()))

    def _membership(self, month, enabled, trust, useful, shock):
        s = self.s
        old = self.active | self.suspended
        rng = np.random.default_rng([s.seed, 915, month])
        peers = old[self.peers].mean(axis=1)
        # Neither an outage nor a permanent shutdown is a voluntary departure.
        self.suspended = old if shock == 'outage' else np.zeros(self.n, bool)
        if not enabled:
            self.active = np.zeros(self.n, bool)
        else:
            outlook = .5
            if s.arm == 'kindact' and s.reward > 0:
                outlook = .5 * trust + .5 * useful
            referral = peers * (.15 + .35 * self.ties)
            join = (.015 + referral + .06 * self.ever + .03 * self.intrinsic)
            join *= .65 + .7 * outlook
            leave = (.012 + .14 * self.burnout + .022 * np.minimum(self.idle, 5)
                     + .12 * (.5 - outlook) - .025 * peers)
            probability = np.where(old, 1 - np.clip(leave, .005, .95), join)
            self.active = (self.founders.copy() if month == 1
                           else rng.random(self.n) < probability * self._friction())
        result = dict(active=int(self.active.sum()), new_members=int((self.active & ~self.ever).sum()),
                      departures=int((old & ~self.active).sum()) if enabled else 0,
                      returns=int((self.active & ~old & self.ever).sum()))
        self.ever |= self.active
        return result

    def _reward(self, task, worker, wallets):
        s = self.s
        k = self.kind[task]
        if s.reward_rule == 'effort':
            factor = HOURS[k] / 3.
        elif s.reward_rule == 'scarcity':
            availability = (self.skill >= SKILL).mean(axis=0)
            factor = .7 / np.maximum(.25, availability[k])
        elif s.reward_rule == 'impact':
            factor = self.urgency[task] * VALUE[k] / 2.
        else:
            factor = np.ones(task.size)
        if s.governance == 'weighted':
            factor *= (.8 + .4 * wallets[worker] / (50 + wallets[worker]))
        elif s.governance == 'captured':
            factor *= np.where(self.strategic[worker], 1.8, .8)
        return s.reward * factor

    def _candidates(self, channel, rng):
        """One invitation per live request in each channel. Draw all slots for pairing."""
        size = len(self.owner)
        requester = np.minimum(self.owner * 2 + rng.integers(2, size=size), self.n - 1)
        if channel == 'informal':
            return self.peers[requester, rng.integers(1, 4, size)]
        if channel == 'platform' and self.s.network == 'local':
            return (requester + rng.integers(2, min(32, max(2, self.n)) + 1, size)) % self.n
        return rng.integers(self.n, size=size)

    def step(self, month, wallets, trust, useful, shock, enabled):
        """Close a single community month before the caller clears this month's CC."""
        if month != self.month + 1:
            raise ValueError('Community months must be consecutive and one-based')
        self.month = month
        s, n = self.s, self.n
        enabled = enabled and s.arm != 'conventional' and shock not in ('outage', 'withdrawal')
        currency = enabled and s.arm == 'kindact'
        rng = np.random.default_rng([s.seed, 913, month])
        self.income = self.base_income * (.75 if shock == 'recession' else 1.)
        self.cash_need = 2400 / (2400 + self.income)
        self.busy = rng.random(n) < np.where(self.busy, .7, .07)
        capacity = self.time * (1 - .6 * self.burnout) * np.where(self.busy, .25, 1.)
        capacity *= .65 if shock == 'disaster' else 1.
        stats = self._demand(month, shock)
        stats.update(self._membership(month, enabled, trust, useful, shock))
        budget = np.bincount(self.house, .06 * self.income)
        if currency:
            budget = np.maximum(0, budget - np.bincount(self.house, s.access_fee * self.active))
        labour = np.zeros(n)
        hours = np.zeros((4, n))
        served = np.zeros(self.h, bool)
        helped = np.zeros(n, bool)
        completed = np.zeros(n, bool)
        offered = np.zeros(n, bool)
        accepted = np.zeros(n, bool)
        approved = np.zeros(n)
        payments = []
        failures = resolved = platform_resolved = 0
        fees_usd = 0.
        # Platform gets first consideration for posted requests only. Existing
        # channels remain available if no match, refusal or failed completion.
        posted = np.bincount(self.house, self.active) > 0
        for c in (3, 0, 1, 2):
            platform = c == 3
            if platform and not enabled:
                continue
            draw = np.random.default_rng([s.seed, 914, month, c])
            w = self._candidates(CHANNELS[c], draw)
            fit, choice, finish, preference = draw.random((4, len(w)))
            k = self.kind
            feasible = (self.open & (self.house[w] != self.owner)
                        & (self.skill[w, k] >= SKILL[k])
                        & (capacity[w] - labour[w] >= HOURS[k]))
            if platform:
                feasible &= posted[self.owner] & self.active[w] & (fit < s.task_fit)
            elif c == 0:
                feasible &= self.informal[w] & (fit < .3 + .7 * self.ties[w])
            elif c == 1:
                feasible &= self.formal[w]
            else:
                feasible &= (budget[self.owner] >= HOURS[k] * 25) & (fit < .65)
            tasks = np.flatnonzero(feasible)
            if not tasks.size:
                continue
            rewards = (self._reward(tasks, w[tasks], wallets) if currency and platform
                       else np.zeros(len(tasks)))
            priority = preference[tasks] + self.urgency[tasks] + .1 * (month - self.born[tasks])
            # Reward optimisers favour high CC/hour. Each channel can schedule
            # one task per worker, and a household can buy one paid service.
            if platform:
                priority += self.strategic[w[tasks]] * rewards / (50 * HOURS[k[tasks]])
            order = np.argsort(-priority)
            _, ix = np.unique(w[tasks[order]], return_index=True)
            selected = np.sort(order[ix])
            if c == 2:
                _, ix = np.unique(self.owner[tasks[selected]], return_index=True)
                selected = selected[ix]
            t = tasks[selected]
            worker, kind = w[t], k[t]
            pay = rewards[selected]
            intrinsic = np.clip(.22 + .65 * self.intrinsic[worker] - .25 * self.burnout[worker]
                                + .1 * self.ties[worker], 0, 1)
            if platform:
                offered[worker] = True
                intrinsic = np.clip(intrinsic + .15 * s.recognition * self.reputation[worker], 0, 1)
                chance = _willingness(s.theory, self.ranks[worker], intrinsic,
                                      pay * useful[worker] / HOURS[kind], pay,
                                      self.reciprocity[worker], self.cash_need[worker])
            elif c == 2:
                chance = .7 + .25 * self.cash_need[worker]
            else:
                chance = np.clip(intrinsic + .15 * self.reciprocity[worker], 0, 1)
            take = choice[t] < chance
            if platform:
                accepted[worker[take]] = True
            labour[worker[take]] += HOURS[kind[take]]
            hours[c, worker[take]] += HOURS[kind[take]]
            quality = np.clip(.55 + .45 * self.skill[worker, kind] - .18 * self.burnout[worker], 0, 1)
            success = take & (finish[t] < quality)
            failures += int((take & ~success).sum())
            done = t[success]
            people, kinds, homes = worker[success], kind[success], self.owner[done]
            self.open[done] = False
            resolved += len(done)
            helped[people] = True
            served[homes] = True
            if c == 2:
                fees_usd += float(25 * HOURS[kinds].sum())
            if platform:
                completed[people] = True
                platform_resolved += len(done)
                if currency:
                    approved[people] = pay[success]
                    payments.extend((int(i), float(approved[i]), False) for i in people)
                self.reputation[people] = .8 * self.reputation[people] + .2
            # Repeated work in the same category refreshes a service rather than
            # duplicating its benefit. Coaching also transfers skill to recipients.
            self.skill[people, kinds] += .04 * (1 - self.skill[people, kinds])
            students = 2 * homes[kinds == 2]
            self.skill[students] += .05 * (1 - self.skill[students])
            self.durable[homes, kinds] = DURATION[kinds]
            self.service[homes, kinds] = self.urgency[done] * quality[success] * VALUE[kinds] / DURATION[kinds]
            # A successful provider can become a future local contact.
            self.peers[homes * 2, 3] = people

        # Short check-ins and errands outside the household have no ticket or CC
        # certificate. Draw opportunities even where work already used the time.
        small = np.random.default_rng([s.seed, 916, month])
        contact = self.peers[self.ids, small.integers(1, 4, size=n)]
        short_request = (self.informal & (self.house != self.house[contact])
                         & (small.random(n) < getattr(s, 'short_help_rate', .6)))
        short = short_request & (capacity - labour >= .5)
        labour[short] += .5
        hours[0, short] += .5
        helped |= short
        served[self.house[contact[short]]] = True
        stats.update(short_help=int(short.sum()), short_help_hours=float(short.sum()) / 2,
                     short_help_blocked=int((short_request & ~short).sum()))

        # A split claim duplicates a verified receipt. A sham claim creates no
        # service. Neither is counted as a resolved need or a genuine return.
        attempt = (currency & self.active & self.strategic & (s.reward > 0)
                   & (rng.random(n) < .25 + .45 * completed))
        detection = s.verification * (.65 if s.governance == 'captured' else 1.)
        caught = attempt & (rng.random(n) < detection)
        fraud = np.flatnonzero(attempt & ~caught)
        payments.extend((int(i), float(approved[i] or s.reward), True) for i in fraud)
        self.reputation[caught] = 0.
        self.reputation *= .98
        self.idle = np.where(completed, 0, self.idle + self.active)
        self.reciprocity = np.clip(.85 * self.reciprocity + .3 * served[self.house], 0, 1)
        self.burnout = np.clip(.8 * self.burnout + .50 * labour / capacity
                               - .1 * s.support * completed, 0, 1)
        expired = self.open & (month - self.born + 1 >= DEADLINE[self.kind])
        self.open[expired] = False
        missed = np.bincount(self.owner[expired], minlength=self.h) > 0
        self.ties = np.clip(.99 * self.ties + .025 * (helped | served[self.house])
                            - .03 * missed[self.house], 0, 1)
        benefit = np.sum(self.service * (self.durable > 0), axis=1)
        low_income = np.bincount(self.house, self.base_income) / np.bincount(self.house) < 2400
        self.informal_this_month = hours[0] > 0
        self.formal_this_month = hours[1] > 0
        self.informal_ever |= self.informal_this_month
        self.formal_ever |= self.formal_this_month
        self.platform_labor = hours[3]
        follow = (self.first == month - 1) & (month > 1)
        first = completed & (self.first == 0)
        self.first[first] = month
        stats.update(
            resolved=resolved, unmet=int(self.open.sum()), expired=int(expired.sum()),
            benefit=float(benefit.sum()), recipient_benefit_low_income=float(benefit[low_income].sum()),
            volunteer_hours=float(hours[:2].sum()), informal_hours=float(hours[0].sum()),
            formal_hours=float(hours[1].sum()), paid_hours=float(hours[2].sum()),
            platform_hours=float(hours[3].sum()), help_hours=float(labour.sum()),
            capacity_hours=float(capacity.sum()), paid_services_usd=fees_usd,
            platform_resolved=platform_resolved, failed=failures, first_workers=int(first.sum()),
            follow_up=int(follow.sum()), offered=int((follow & offered).sum()),
            returned=int((follow & completed).sum()), no_offer=int((follow & ~offered).sum()),
            declined=int((follow & offered & ~accepted).sum()),
            unfinished=int((follow & accepted & ~completed).sum()),
            fraud_attempts=int(attempt.sum()), fraud_paid=len(fraud),
            split_claims=int((attempt & completed).sum()), active_ties=int((self.ties > .5).sum()),
            burnout_count=int((self.burnout > .7).sum()),
            harmed=int((missed[self.house] | (self.burnout > .7)).sum()))
        merchants = self.shop & self.active & (rng.random(n) < .35 + .65 * trust) & currency
        return stats, payments, labour, merchants
