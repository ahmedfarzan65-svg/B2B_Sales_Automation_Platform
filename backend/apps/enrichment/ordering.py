"""Provider ordering (FR-ENR-03): learned hit rate per cost, with fixed and seeded-random baselines (RQ2)."""
import random

MODES = ("fixed", "random", "hit_rate_per_cost")
FREE_COST = 0.001  # a free source still needs a finite ratio


def hit_rate(stats, provider, fields):
    """Laplace-smoothed share of lookups that returned each wanted field, averaged."""
    rates = []
    for name in fields:
        attempts, hits = stats.get((provider, name), (0, 0))
        rates.append((hits + 1) / (attempts + 2))
    return sum(rates) / len(rates) if rates else 0.0


def base_order(providers, mode, fields, stats, prices, supports):
    """providers: the allowed names in the caller's preferred order. Drops those that supply nothing wanted."""
    useful = [p for p in providers if set(supports[p]) & set(fields)]
    if mode != "hit_rate_per_cost":
        return useful

    def value(name):
        wanted = [f for f in fields if f in supports[name]]
        coverage = len(wanted) / len(fields)
        return hit_rate(stats, name, wanted) * coverage / max(float(prices[name]), FREE_COST)
    return sorted(useful, key=value, reverse=True)


def order_for(subject_id, mode, order, seed):
    """The random baseline shuffles per record, reproducibly from the run seed."""
    if mode != "random":
        return list(order)
    shuffled = list(order)
    random.Random(f"{seed}:{subject_id}").shuffle(shuffled)
    return shuffled
