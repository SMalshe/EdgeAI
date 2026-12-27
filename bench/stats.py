"""The statistics a comparison needs before anyone quotes it. Standard library only.

  wilson         confidence interval for one pass rate
  mcnemar_exact  paired test: same tasks, two conditions, only the tasks where
                 they DISAGREE carry information
  paired_diff_ci bootstrap interval for the difference in pass rate, resampling
                 tasks (the unit that was sampled), seeded so it is reproducible
  clustered_diff the same with several trials per task: whole tasks are
                 resampled, because trials of one task are not independent
  holm           step-down correction when one reference is compared with many
                 conditions - twenty ablations at p<0.05 will "find" one effect
                 by chance alone
  pass_hat_k     tau-bench's reliability metric: the chance that k independent
                 attempts at a task ALL succeed, estimated without bias from n
"""
import math
import random


def wilson(k, n, z=1.96):
    """Wilson interval for k passes in n runs; 95% by default."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def mcnemar_exact(b, c):
    """Two-sided exact McNemar p from the discordant counts: b tasks only the
    first condition passed, c only the second."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def paired_diff_ci(pairs, reps=2000, seed=0, alpha=0.05):
    """pairs: [(ref_pass, other_pass)] per task, as 0/1. Returns (diff, lo, hi)
    for other minus ref."""
    if not pairs:
        return (0.0, 0.0, 0.0)
    n = len(pairs)
    diff = sum(o - r for r, o in pairs) / n
    rng = random.Random(seed)
    boots = sorted(sum(o - r for r, o in (pairs[rng.randrange(n)] for _ in range(n))) / n
                   for _ in range(reps))
    lo = boots[int(alpha / 2 * reps)]
    hi = boots[min(reps - 1, int((1 - alpha / 2) * reps))]
    return (diff, lo, hi)


def clustered_diff(ref, other, reps=2000, seed=0, alpha=0.05):
    """ref, other: {task: [values over trials]}. (diff, lo, hi) for the mean of
    other minus the mean of ref, every task weighted equally, tasks resampled."""
    common = sorted(set(ref) & set(other))
    if not common:
        return (0.0, 0.0, 0.0)
    per = [sum(other[t]) / len(other[t]) - sum(ref[t]) / len(ref[t]) for t in common]
    n, rng = len(per), random.Random(seed)
    boots = sorted(sum(per[rng.randrange(n)] for _ in range(n)) / n for _ in range(reps))
    return (sum(per) / n, boots[int(alpha / 2 * reps)], boots[min(reps - 1, int((1 - alpha / 2) * reps))])


def holm(pvalues):
    """Holm's correction for testing several comparisons at once."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def pass_hat_k(successes, attempts, k):
    """The chance that k tries all pass, estimated from the tries made."""
    if attempts < k:
        return None
    return math.comb(successes, k) / math.comb(attempts, k)
