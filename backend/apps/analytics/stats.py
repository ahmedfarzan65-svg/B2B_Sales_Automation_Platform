"""Small exact statistics for A/B results. Pure functions, no database access."""
from math import exp, lgamma


def _log_choose(n, k):
    return lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1)


def fisher_two_sided(hits_a, total_a, hits_b, total_b):
    """Two-sided p-value of Fisher's exact test for two proportions (valid for small counts too)."""
    hits, total = hits_a + hits_b, total_a + total_b

    def log_p(x):
        return _log_choose(total_a, x) + _log_choose(total_b, hits - x) - _log_choose(total, hits)

    observed = log_p(hits_a) + 1e-7  # tables as likely as the observed one count, despite rounding
    low, high = max(0, hits - total_b), min(total_a, hits)
    return min(1.0, sum(exp(p) for p in map(log_p, range(low, high + 1)) if p <= observed))
