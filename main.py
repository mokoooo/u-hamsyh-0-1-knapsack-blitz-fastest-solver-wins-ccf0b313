#!/usr/bin/env python3
"""Exact 0/1 knapsack solver for make.fun
u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313.

Reads one batch file from the input directory (the only ``*.in`` file
there) and writes one answer line per case to the output directory
(``<id>.out``). Input/output directories come from the
``MAKEFUN_INPUT_DIR`` / ``MAKEFUN_OUTPUT_DIR`` environment variables
when set, and default to ``/input`` / ``/output`` (the grading
sandbox mounts). An empty input directory is a no-op that exits 0
(the kit pre-flight runs the entry with no input file present).

Method, chosen per case by the cheapest feasible exact method
(the brief guarantees every case meets at least one of the four
bounds; a Pareto-frontier DP is kept as an exact fallback):

1. every usable item fits (total weight <= W): the answer is the
   total value;
2. n * W <= 2,000,000: DP over capacities, vectorised with C-level
   ``map``/``islice`` passes (no per-cell Python loop);
3. n * total_value <= 2,000,000: DP over values (min weight per
   exact value), same vectorised form, answer via a C-level suffix
   minimum plus ``bisect``;
4. n <= 30: meet in the middle (subset sums, dominated-pair prune,
   binary search).

Standard library only; deterministic; no network; no writes outside
the output directory. Output files are chmod 0644 so the grader (a
different user) can read them.
"""

import os
from bisect import bisect_left, bisect_right
from itertools import accumulate, islice

# The brief's bounds: a DP table is only built while it stays at or
# under this many cells.
DP_CELL_LIMIT = 2_000_000
# Meet in the middle is only feasible for small n.
MITM_MAX_N = 30


def dp_over_capacities(items, W):
    """Max value with capacity W. items: list of (weight, value)."""
    dp = [0] * (W + 1)
    for w, v in items:
        if w > W:
            continue  # defensive: main() filters to usable items only,
        # so this is unreachable from grading; it only hardens direct calls.
        # dp[c] = max(dp[c], dp[c - w] + v) for c >= w, evaluated as
        # C-level map passes over slices (no per-cell Python loop).
        # The right-hand side is fully materialised before the slice
        # assignment, so there is no aliasing hazard.
        dp[w:] = list(map(max,
                          islice(dp, w, None),
                          map(v.__add__, islice(dp, 0, W + 1 - w))))
    return dp[W]


def dp_over_values(items, W, total_value, total_weight):
    """Max value with capacity W via min-weight-per-value DP."""
    INF = total_weight + 1  # larger than any reachable weight
    dp = [INF] * (total_value + 1)
    dp[0] = 0
    for w, v in items:
        # dp[x] = min(dp[x], dp[x - v] + w) for x >= v.
        dp[v:] = list(map(min,
                          islice(dp, v, None),
                          map(w.__add__, islice(dp, 0, total_value + 1 - v))))
    # Answer: largest x with dp[x] <= W. Suffix minima (C-level) are
    # non-increasing, so bisect on the negated sequence finds it.
    suffix_min = list(accumulate(reversed(dp), min))
    i = bisect_left(suffix_min, -W, key=lambda x: -x)
    return total_value - i


def meet_in_the_middle(items, W):
    """Exact solver for n <= 30 via subset sums of two halves."""
    half = len(items) // 2
    first, second = items[:half], items[half:]

    def subset_sums(part):
        sums = [(0, 0)]
        for w, v in part:
            # A subset that already exceeds W can never gain a valid
            # superset (weights only grow), so prune while enumerating.
            sums += [(sw + w, sv + v) for sw, sv in sums if sw + w <= W]
        return sums

    right = subset_sums(second)
    right.sort()  # by weight, then value
    # Keep only Pareto-optimal pairs: increasing weight, strictly
    # increasing best value so far.
    rw = []
    rv = []
    best = -1
    for w, v in right:
        if v > best:
            best = v
            rw.append(w)
            rv.append(v)
    ans = 0
    for w, v in subset_sums(first):
        rem = W - w
        j = bisect_right(rw, rem) - 1
        if j >= 0:
            total = v + rv[j]
            if total > ans:
                ans = total
    return ans


def pareto_frontier(items, W):
    """Exact fallback: DP over nondominated (weight, value) pairs."""
    frontier = [(0, 0)]  # sorted by weight, values strictly increasing
    for w, v in items:
        merged = []
        new = [(fw + w, fv + v) for fw, fv in frontier if fw + w <= W]
        i = j = 0
        # Merge the two weight-sorted lists, keeping the better value
        # at each weight.
        while i < len(frontier) or j < len(new):
            if j >= len(new) or (i < len(frontier)
                                 and frontier[i][0] <= new[j][0]):
                cand = frontier[i]
                i += 1
            else:
                cand = new[j]
                j += 1
            if merged and merged[-1][0] == cand[0]:
                if cand[1] > merged[-1][1]:
                    merged[-1] = cand
            else:
                merged.append(cand)
        # Prune dominated pairs (keep strictly increasing values).
        pruned = []
        best = -1
        for fw, fv in merged:
            if fv > best:
                best = fv
                pruned.append((fw, fv))
        frontier = pruned
    return frontier[-1][1] if frontier else 0


def solve_case(items, W):
    """items: usable items only (weight <= W, value > 0)."""
    n = len(items)
    if n == 0:
        return 0
    total_weight = 0
    total_value = 0
    for w, v in items:
        total_weight += w
        total_value += v
    if total_weight <= W:
        return total_value
    cost_cap = n * W
    cost_val = n * total_value
    # Rough cost model in common units: one DP cell ~1 unit, one
    # meet-in-the-middle subset ~20 units (tuple + sort + search).
    cost_mitm = None
    if n <= MITM_MAX_N:
        cost_mitm = (2 ** (n // 2) + 2 ** (n - n // 2)) * 20
    options = []
    if cost_cap <= DP_CELL_LIMIT:
        options.append((cost_cap, 0))
    if cost_val <= DP_CELL_LIMIT:
        options.append((cost_val, 1))
    if cost_mitm is not None:
        options.append((cost_mitm, 2))
    if options:
        options.sort()
        method = options[0][1]
        if method == 0:
            return dp_over_capacities(items, W)
        if method == 1:
            return dp_over_values(items, W, total_value, total_weight)
        return meet_in_the_middle(items, W)
    # No bound met (the brief says this cannot happen): exact fallback.
    return pareto_frontier(items, W)


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        names = os.listdir(in_dir)
    except OSError:
        return 0
    in_name = None
    for name in names:
        if name.endswith(".in"):
            in_name = name
            break
    if in_name is None:
        # No input file (kit pre-flight runs with an empty input dir):
        # nothing to answer; exit 0 without writing anything.
        return 0
    with open(os.path.join(in_dir, in_name), "rb") as f:
        data = f.read()
    nums = list(map(int, data.split()))
    if not nums:
        answers = []
    else:
        t = nums[0]
        idx = 1
        answers = []
        for _ in range(t):
            n = nums[idx]
            W = nums[idx + 1]
            idx += 2
            items = []
            for _ in range(n):
                w = nums[idx]
                v = nums[idx + 1]
                idx += 2
                if w <= W and v > 0:
                    items.append((w, v))
            answers.append(str(solve_case(items, W)))
    out_name = in_name[:-3] + ".out" if in_name.endswith(".in") else in_name + ".out"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, out_name)
    with open(out_path, "w", encoding="utf-8") as f:
        if answers:
            f.write("\n".join(answers))
            f.write("\n")
    os.chmod(out_path, 0o644)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
