"""Sample-size arithmetic. Every number the synopsis prints as 'derived' comes from here, never from a model."""
from __future__ import annotations

import math
from typing import Optional

from scipy import stats


def power_two_proportions(p1: float, p0: float, n: float, alpha: float = 0.05) -> float:
    """Two-sided test of two proportions, n per arm, normal approximation (pooled null, unpooled alternative)."""
    pb = (p1 + p0) / 2
    z = stats.norm.ppf(1 - alpha / 2)
    se0 = math.sqrt(2 * pb * (1 - pb) / n)
    se1 = math.sqrt(p1 * (1 - p1) / n + p0 * (1 - p0) / n)
    return float(stats.norm.cdf((abs(p1 - p0) - z * se0) / se1))


def power_two_means(diff: float, sd: float, n: float, alpha: float = 0.05) -> float:
    """Two-sided two-sample t-test, n per arm, equal SD."""
    df = 2 * n - 2
    nc = abs(diff) / (sd * math.sqrt(2 / n))
    tc = stats.t.ppf(1 - alpha / 2, df)
    return float(1 - stats.nct.cdf(tc, df, nc) + stats.nct.cdf(-tc, df, nc))


def power(calc, n: float, alpha: Optional[float] = None) -> float:
    a = calc.alpha if alpha is None else alpha
    if calc.kind == "proportion":
        return power_two_proportions(calc.treatment, calc.control, n, a)
    return power_two_means(calc.difference, calc.sd, n, a)


def n_per_arm(calc, target: float = 0.9, alpha: Optional[float] = None) -> int:
    """Smallest n per arm reaching the target power."""
    n = 3
    while power(calc, n, alpha) < target:
        n += 1
        if n > 100000:
            raise ValueError("no sample size below 100,000 per arm reaches the target power")
    return n


def smallest_significant_difference(sd: float, n: float, alpha: float = 0.05) -> float:
    """Smallest observed mean difference that reaches p < alpha with n per arm."""
    return float(stats.t.ppf(1 - alpha / 2, 2 * n - 2) * sd * math.sqrt(2 / n))


def pct(x: float) -> str:
    """Power as text. Never rounds up to 100%."""
    if x > 0.9999:
        return "over 99.99%"
    if x > 0.999:
        return "over 99.9%"
    return f"{100 * x:.1f}%"
