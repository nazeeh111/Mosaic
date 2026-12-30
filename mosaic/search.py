"""Bounded search policies. No agents, subprocesses or filesystem access."""

from __future__ import annotations

import itertools
import random
from collections import Counter
from functools import cached_property

from .diagnosis import explain
from .edits import Space, bits

METHODS = (
    "adaptive",
    "contrast",
    "paired",
    "frozen",
    "whole",
    "consensus",
    "smallest",
    "random",
    "greedy",
    "evolve",
    "additive",
)
ARMS = ("explain", "merge", "subtract", "explore")
LOCAL = ("matched", "global", "neighbor")


def _defaults(context):
    if context.endswith("+paired"):
        return LOCAL
    if context.startswith("blind"):
        return ("merge", "explore", "explain", "subtract")
    return ARMS


def _means(rows, space):
    """Unadjusted per-edit effects on the number of passing obligations."""
    values = {}
    for bit in space.items:
        positive = [r.bit_count() for m, r in rows.items() if m & bit]
        negative = [r.bit_count() for m, r in rows.items() if not m & bit]
        values[bit] = (
            sum(positive) / len(positive) - sum(negative) / len(negative)
            if positive and negative
            else 0
        )
    return values


def _additive(pool, eligible, values):
    def rank(m):
        return -sum(values[b] for b in bits(m)), *_rank(m)

    return min((m for m in pool if eligible(m)), key=rank, default=None)


def _paired(rows, space, eligible, pool, target, policy, force):
    """Translate one-bit interventions to the best measured anchor.

    Estimate gain only on its failing checks and loss only on its passing
    checks. If no identical-context pair exists, fall back to a main effect.
    """
    if not rows or not space.items or (not force and any(space.conflicts.values())):
        return None
    pairs = {
        b: [(v, rows[m | b]) for m, v in rows.items() if not m & b and m | b in rows]
        for b in space.items
    }
    covered = sum(bool(changes) for changes in pairs.values())
    if not force and 2 * covered < len(space.items):
        return None
    values = _means(rows, space)
    observed = 0
    for passed in rows.values():
        observed |= passed
    context = ("blind" if observed != target else "separable") + "+paired"
    for anchor in _best(rows)[:16]:
        passed = rows[anchor]
        proposed = {}
        for b, changes in pairs.items():
            m = anchor ^ b
            if not eligible(m):
                continue
            removing = bool(b & anchor)
            score = values[b] * (-1 if removing else 1)
            if changes:
                total = 0
                for before, after in changes:
                    if removing:
                        before, after = after, before
                    total += (after & ~before & ~passed).bit_count() - (
                        before & ~after & passed
                    ).bit_count()
                score = total / len(changes)
            proposed[m] = score
        if proposed:
            chosen = min(proposed, key=lambda m: (-proposed[m], m))
            if force:
                return chosen, {"arm": "matched"}
            choices = {"matched": chosen, "neighbor": next(iter(proposed))}
            effect = _additive(pool, eligible, values)
            if effect is not None:
                choices["global"] = effect
            order = policy.get(context, LOCAL)
            if sorted(order) != sorted(LOCAL):
                raise ValueError("invalid local policy order")
            arm = next(a for a in order if a in choices)
            return choices[arm], {
                "arm": arm,
                "nominations": choices,
                "context": context,
                "matched_sites": covered,
                "anchor": anchor,
                "predicted_delta": proposed.get(choices[arm]),
            }
    return None


def _rank(mask):
    return mask.bit_count(), mask


def _joins(space, groups, width=48):
    # Each state requests positive and negative literals. Conflicts include
    # overlapping source spans, not just opposing signs of the same atom.
    beam = {(0, 0)}
    for rules in sorted(groups, key=len):
        next_beam = set()
        for yes, no in beam:
            for rule in rules:
                if (
                    yes & rule.absent
                    or no & rule.present
                    or any(space.conflicts[b] & yes for b in bits(rule.present))
                ):
                    continue
                next_beam.add((yes | rule.present, no | rule.absent))
        if next_beam:
            beam = set(sorted(next_beam, key=lambda s: (_rank(s[0]), _rank(s[1])))[:width])
    for yes, no in sorted(beam, key=lambda s: (_rank(s[0]), _rank(s[1]))):
        yield yes
        closed = space.close(yes)
        if closed != yes and not closed & no:
            yield closed


def _consensus(originals):
    """Repeated edit evidence. Deliberately simpler than PatchFusion."""
    support = Counter(b for m in originals for b in bits(m))
    for t in sorted(set(support.values()), reverse=True):
        if t < 2:
            break
        recurrent = sum(b for b, n in support.items() if n >= t)
        yield recurrent
        for m in originals:
            yield m & recurrent


def _sample(space, rng, n):
    active = list(space.items)
    if not active:
        return
    for i in range(n):
        if i % 3:
            m = 0
            for b in rng.sample(active, rng.randint(1, min(6, len(active)))):
                m = space.overlay(m, b)
        else:
            m = 0
            rng.shuffle(active)
            for b in active:
                if rng.randrange(2) and not space.conflicts[b] & m:
                    m |= b
        yield m


def _whole(originals):
    # All unions up to a cap. Skipping structurally conflicting unions is
    # required for the baseline as well as the evidence-guided planner.
    pool = sorted(set(originals) - {0}, key=_rank)
    for size in range(2, len(pool) + 1):
        for combo in itertools.combinations(pool, size):
            mask = 0
            for m in combo:
                mask |= m
            yield mask


def _neighbors(space, parents, rng, method):
    if not parents:
        return
    if method == "evolve":
        population = parents[:12]
        if not space.items:
            return
        for _ in range(96):
            p, q = rng.choices(population, k=2)
            cut = rng.getrandbits(len(space.items))
            child = space.overlay(p & cut, q & ~cut)
            yield (
                space.overlay(child, rng.choice(tuple(space.items))) if rng.randrange(2) else child
            )
    for p in parents[:12]:
        for b in space.items:
            yield p ^ b if p & b else space.overlay(p, b)


def _best(rows):
    return sorted(rows, key=lambda m: (-rows[m].bit_count(), _rank(m)))


class Planner:
    """Choose a distinct executable mask after each measurement.

    Sampled proposals bound planning time when full enumeration is too large.
    A proof of exhaustion uses the enumerator, never an empty proposal queue.
    """

    def __init__(
        self, space: Space, target: int, method="adaptive", seed=0, policy=None, *, compact=False
    ):
        if method not in METHODS:
            raise ValueError(f"unknown method {method}")
        self.space = space
        self.target = target
        self.method = method
        self.policy = policy or {}
        self.compact = compact
        self.rng = random.Random(seed)
        self.universe, self.complete = space.universe()
        self.initial = None
        self.steps = 0

    @cached_property
    def fallback(self):
        # Originals and other early answers need no random fallback pool.
        pool = sorted(self.universe, key=_rank)
        if self.method == "random":
            self.rng.shuffle(pool)
        if self.method == "whole":
            return list(itertools.islice(_whole(self.space.originals), 8192))
        if self.method == "consensus":
            return list(itertools.islice(_consensus(self.space.originals), 8192))
        if self.complete:
            return pool
        sample = list(_sample(self.space, self.rng, 1024))
        if self.method == "random":
            return sample + pool
        return sorted(set(pool + sample + list(self.space.items)), key=_rank)

    def exhausted(self, measured):
        return self.complete and set(self.universe).issubset(measured)

    def _exchange(self, rows, eligible):
        """Prioritize complementary guard/value donors before blind unions."""
        s = self.space
        parents = set(s.originals).intersection(rows)
        candidates = []
        for bit, (host, value) in s.swaps.items():
            for m in parents:
                if not m & host:
                    continue
                candidate = m ^ host ^ bit
                if not eligible(candidate) or not s.parses(candidate):
                    continue
                for p in parents:
                    if not p & value:
                        continue
                    a, b = rows[m], rows[p]
                    if not a & ~b or not b & ~a:
                        continue
                    score = (
                        -(a | b).bit_count(),
                        s.exchange_size[bit],
                        -a.bit_count(),
                        -b.bit_count(),
                        len(s.items[bit].text),
                        candidate,
                        m,
                        p,
                    )
                    candidates.append(score)
        if candidates:
            *_, candidate, m, p = min(candidates)
            return candidate, {"arm": "exchange", "host": m, "donor": p}
        return None

    def choose(self, rows, seen):
        # Draw the fallback sample before any other use of this RNG.
        fallback = self.fallback

        def eligible(m):
            return m not in seen and self.space.valid(m)

        if self.initial is None:
            self.initial = rows.copy()
        self.steps += 1
        if self.method == "adaptive" and self.space.hints and self.steps % 2:
            # A single missing binding can invalidate a rare branch. Keep a
            # nearly complete implementation intact and try its provider.
            for parent in _best(rows)[:16]:
                if (self.target ^ rows[parent]).bit_count() != 1:
                    continue
                linked = self.space.close(parent)
                new = linked & ~parent
                if not 1 <= new.bit_count() <= 2:
                    continue
                if not any(self.space.hints.get(b, 0) & new for b in bits(parent)):
                    continue
                if eligible(linked) and self.space.parses(linked):
                    return linked, {"arm": "link", "anchor": parent, "providers": new}
        if self.method == "adaptive" and self.space.swaps and self.steps % 2:
            exchange = self._exchange(rows, eligible)
            if exchange:
                return exchange
        if self.method == "additive":
            choice = _additive(fallback, eligible, _means(rows, self.space))
            if choice is not None:
                return choice, {"arm": "additive"}
        # Try a direct signed composition first when every check has a witness.
        witnessed = 0
        for r in rows.values():
            witnessed |= r
        if self.method == "paired" or (
            self.method == "adaptive" and (self.steps > 1 or witnessed != self.target)
        ):
            choice = _paired(
                rows,
                self.space,
                eligible,
                fallback,
                self.target,
                self.policy,
                self.method == "paired",
            )
            if choice is not None:
                return choice
        if self.method in ("greedy", "evolve"):
            for m in _neighbors(self.space, _best(rows), self.rng, self.method):
                if eligible(m):
                    return m, {"arm": self.method}
        if self.method in ("adaptive", "contrast", "frozen"):
            data = self.initial if self.method == "frozen" else rows
            proposal = self._plan(data, eligible)
            if proposal is not None:
                return proposal
        for m in fallback:
            if eligible(m):
                return m, {"arm": "enumerate"}
        return None

    def _plan(self, rows, eligible):
        s = self.space
        if not rows or not s.items:
            return None
        parents = _best(rows)[:16]
        groups = []
        unknown = 0
        # Checks with identical pass/fail columns share an explanation.
        columns = {}
        for obligation in bits(self.target):
            column = tuple(m for m, r in rows.items() if r & obligation)
            if not column:
                unknown += 1
            elif len(column) < len(rows):
                columns[column] = obligation
        for b in columns.values():
            groups.append(explain(rows, b))
        context = ("blind" if unknown else "separable") + (
            "+conflict" if any(s.conflicts.values()) else ""
        )
        pool = {}

        def offer(m, arm):
            if eligible(m):
                pool.setdefault(m, set()).add(arm)

        for m in _joins(s, groups):
            offer(m, "explain")
        for derived, (host, _) in s.recipes.items():
            offer(derived, "subtract")
            for parent in parents:
                if parent & host or unknown:
                    offer(s.overlay(parent, derived), "subtract")
        for a, b in itertools.permutations(parents, 2):
            offer(s.overlay(a, b), "merge")
            offer(a & b, "subtract")
            offer(a & ~b, "subtract")
        for p in parents:
            offer(s.close(p), "merge")
            for bit in itertools.islice(bits(p), 64):
                offer(s.drop(p, bit), "subtract")
        for m in itertools.islice(_consensus(s.originals), 64):
            offer(m, "subtract")
        for m in itertools.islice(s.items, 128):
            offer(s.close(m), "explore")
            offer(m, "explore")
        for m in _sample(s, self.rng, 48):
            offer(m, "explore")
        for m in self.universe if self.complete and len(self.universe) <= 256 else ():
            offer(m, "explore")
        if not pool:
            return None

        # Favor candidates satisfying observed contrasts. For unseen behavior,
        # propose new pairwise interactions between previously separate donors.
        partners = {}
        for m in rows:
            for b in bits(m):
                partners[b] = partners.get(b, 0) | m

        def score(mask):
            predicted = sum(any(r.matches(mask) for r in group) for group in groups)
            missing_deps = (s.close(mask) & ~mask).bit_count()
            new_pairs = sum((mask & ~partners.get(b, b)).bit_count() for b in bits(mask)) // 2
            nearest = min((p ^ mask).bit_count() for p in parents)
            size = mask.bit_count()
            # Cap pair rewards so a large edit cannot win by size alone.
            curiosity = min(4, new_pairs) + min(2, nearest)
            return (
                predicted - missing_deps,
                int(unknown > 0 and bool(mask & sum(s.recipes))),
                curiosity if unknown else 0,
                -size,
                -nearest,
                # An edit bit can be a comma or a whole function. Resolve
                # otherwise equal explanations by the amount of source touched.
                -sum(
                    s.items[b].end - s.items[b].start + len(s.items[b].text or "")
                    for b in bits(mask)
                )
                if self.compact and not unknown
                else 0,
                -mask,
            )

        choices = {}
        for m in sorted(pool, key=score, reverse=True):
            for arm in sorted(pool[m]):
                choices.setdefault(arm, m)
        # A common failed sub-edit can survive majority voting. Prefer
        # compact inversions consistent with measured behavior before broad
        # interactions. This order is a proposal, never a proof.
        if unknown and s.recipes and self.method == "adaptive":

            def inverse_key(m):
                changed = sum(
                    max(1, s.items[b].end - s.items[b].start) + len(s.items[b].text or "")
                    for b in bits(m)
                )
                return not s.parses(m), -score(m)[0], changed, _rank(m)

            pick = min(
                (m for m, arms in pool.items() if "subtract" in arms and m & sum(s.recipes)),
                key=inverse_key,
                default=None,
            )
            if pick is not None:
                choices["subtract"] = pick
        defaults = _defaults(context)
        order = self.policy.get(context, defaults)
        if sorted(order) != sorted(ARMS):
            raise ValueError("invalid search policy")
        # Prevent starvation of exploration and the finite fallback.
        if unknown and s.recipes and self.steps % 3 == 1 and not self.policy.get(context):
            order = ["subtract", *order]
        if self.method in ("adaptive", "contrast") and self.steps % 7 == 0:
            return None
        if self.method in ("adaptive", "contrast") and self.steps % 4 == 0:
            order = ["explore", *order]
        arm = next(a for a in order if a in choices)
        m = choices[arm]
        return m, {
            "arm": arm,
            "context": context,
            "nominations": choices,
            "contrasts": len(groups),
            "unseen_checks": unknown,
        }


def fit(records):
    """Learn an ordering from completed, independently checked searches.

    Only count nominations whose outcomes were actually measured. One vote
    per (training task, context, arm) prevents long traces dominating.
    """
    support = {}
    sources = set()
    for rec in records:
        if rec["task"] in sources:
            raise ValueError("training task repeated")
        sources.add(rec["task"])
        for context, arms in rec["votes"].items():
            counts = support.setdefault(context, {a: [0, 0] for a in _defaults(context)})
            for arm, hit in arms.items():
                counts[arm][0] += int(hit)
                counts[arm][1] += 1
    order = {}
    for ctx, counts in support.items():
        default = _defaults(ctx)

        def utility(arm, counts=counts, default=default):
            yes, total = counts[arm]
            return ((yes + 1) / (total + 2), -default.index(arm))

        order[ctx] = sorted(default, key=utility, reverse=True)
    return {"version": 1, "order": order, "support": support, "tasks": sorted(sources)}


def feedback(report, passed):
    # Restrict feedback to tested nominations. A nominated but unmeasured
    # proposal never becomes a training negative.
    votes = {}
    # A larger pre-reduction passing tree has no independent decision.
    unknown = report.get("first_winner") if report.get("first_winner") != report["winner"] else None
    known = {r["mask"] for r in report["trace"] if r["passed"] is not None and r["mask"] != unknown}
    for row in report["trace"]:
        why = row["decision"]
        if "nominations" in why:
            ctx = votes.setdefault(why["context"], {})
            for arm, mask in why["nominations"].items():
                if mask in known:
                    ctx[arm] = ctx.get(arm, False) or (passed and mask == report["winner"])
    return votes
