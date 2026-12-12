"""Ordering the delivery stops: the Traveling Salesman Problem (TSP).

Input: a k x k matrix D where D[i][j] is the road distance from stop i to
stop j. Stop 0 is the depot. A tour starts at the depot, visits every other
stop exactly once and returns to the depot. We want the shortest tour.

D is not symmetric: one-way streets make D[i][j] != D[j][i] in general.
D does satisfy the triangle inequality, because each entry is itself a
shortest-path distance.

Deciding "is there a tour of length <= L?" is NP-complete, so no known
algorithm is polynomial. We provide:

  exact methods (small k only)
    brute_force        O(k!)              tries every order
    held_karp          O(k^2 * 2^k)       dynamic programming over subsets

  heuristics (any k, no optimality guarantee)
    nearest_neighbor   O(k^2)             greedy: always go to the closest unvisited stop
    two_opt            O(k^2) per pass    local search: reverse segments while it helps
    or_opt             O(k^2) per pass    local search: move short runs of stops while it helps
    simulated_annealing                   randomized local search that can escape local minima

A tour is a list of stop indices that starts with 0, e.g. [0, 3, 1, 2].
The return leg to the depot is implied.
"""

from __future__ import annotations

import itertools
import math
import random

INF = float("inf")


def tour_cost(tour: list[int], D: list[list[float]]) -> float:
    """Total length of the closed tour (including the leg back to the depot)."""
    total = 0.0
    for a, b in zip(tour, tour[1:]):
        total += D[a][b]
    return total + D[tour[-1]][tour[0]]


def is_valid_tour(tour: list[int], k: int) -> bool:
    return len(tour) == k and tour[0] == 0 and sorted(tour) == list(range(k))


# --------------------------------------------------------------------------
# Exact algorithms
# --------------------------------------------------------------------------

def brute_force(D: list[list[float]]) -> tuple[list[int], float]:
    """Try all (k-1)! orders of the non-depot stops. Only for k <= ~10."""
    k = len(D)
    if k == 1:
        return [0], 0.0
    best, best_cost = None, INF
    for perm in itertools.permutations(range(1, k)):
        tour = [0, *perm]
        c = tour_cost(tour, D)
        if c < best_cost:
            best, best_cost = tour, c
    return best, best_cost


def held_karp(D: list[list[float]]) -> tuple[list[int], float]:
    """Held-Karp dynamic program (1962).

    Subproblem: best[S][j] = length of the shortest path that starts at the
    depot, visits exactly the stops in set S (a bitmask over stops 1..k-1),
    and ends at stop j (which must be in S).

    Recurrence: best[S][j] = min over i in S - {j} of best[S - {j}][i] + D[i][j]
    Base case:  best[{j}][j] = D[0][j]
    Answer:     min over j of best[ALL][j] + D[j][0]

    There are 2^(k-1) subsets and k-1 end stops, and each entry looks at up to
    k-1 predecessors, so time is O(k^2 * 2^k) and memory is O(k * 2^k).
    Exponential, but far better than k! : for k = 13 the inner loop runs
    2^12 * 12 * 12, about 590,000 times, instead of trying 12! = 479 million
    tours.

    Implementation note: the loop below fills the table "forward" (from each
    best[S][j], try extending to a stop t not in S). That computes exactly the
    same minimum as the recurrence above, and visiting S in increasing
    numeric order guarantees every smaller subset is finished first.
    """
    k = len(D)
    if k == 1:
        return [0], 0.0
    m = k - 1                       # stops 1..k-1 are bits 0..m-1
    full = (1 << m) - 1
    best = [[INF] * m for _ in range(1 << m)]
    came_from = [[-1] * m for _ in range(1 << m)]
    for j in range(m):
        best[1 << j][j] = D[0][j + 1]

    for S in range(1, 1 << m):      # increasing numeric order => subsets come first
        row = best[S]
        for j in range(m):
            if not (S >> j) & 1 or row[j] == INF:
                continue
            base = row[j]
            # extend the path ending at j by one more stop t not yet in S
            for t in range(m):
                if (S >> t) & 1:
                    continue
                S2 = S | (1 << t)
                cand = base + D[j + 1][t + 1]
                if cand < best[S2][t]:
                    best[S2][t] = cand
                    came_from[S2][t] = j

    # close the tour
    best_cost, last = INF, -1
    for j in range(m):
        c = best[full][j] + D[j + 1][0]
        if c < best_cost:
            best_cost, last = c, j

    # walk the came_from table backwards to recover the order
    order = []
    S, j = full, last
    while j != -1:
        order.append(j + 1)
        prev = came_from[S][j]
        S &= ~(1 << j)
        j = prev
    order.reverse()
    return [0, *order], best_cost


# --------------------------------------------------------------------------
# Heuristics
# --------------------------------------------------------------------------

def nearest_neighbor(D: list[list[float]], start: int = 0) -> list[int]:
    """Greedy construction: from the current stop, drive to the closest stop
    not yet visited. O(k^2). Fast, but early greedy choices can force a long
    detour at the end of the tour."""
    k = len(D)
    unvisited = set(range(k)) - {start}
    tour = [start]
    while unvisited:
        cur = tour[-1]
        nxt = min(unvisited, key=lambda j: (D[cur][j], j))   # j breaks ties deterministically
        tour.append(nxt)
        unvisited.remove(nxt)
    return tour


def _prefix_costs(tour: list[int], D: list[list[float]]):
    """fwd[p] = cost of driving tour[0] -> ... -> tour[p] in tour order.
    bwd[p] = cost of driving the same stops in the opposite direction,
    i.e. tour[p] -> ... -> tour[0]. Used to price a segment reversal in O(1)
    even though D is asymmetric."""
    fwd = [0.0] * len(tour)
    bwd = [0.0] * len(tour)
    for p in range(1, len(tour)):
        fwd[p] = fwd[p - 1] + D[tour[p - 1]][tour[p]]
        bwd[p] = bwd[p - 1] + D[tour[p]][tour[p - 1]]
    return fwd, bwd


def reversal_delta(tour, D, i, j, fwd, bwd) -> float:
    """Change in tour cost if we reverse the segment tour[i..j] (1 <= i < j).

    Before:  a -> t_i -> ... -> t_j -> c
    After:   a -> t_j -> ... -> t_i -> c
    The inside of the segment is now driven backwards, which matters on
    one-way streets, so we use the backward prefix sums for it.
    """
    k = len(tour)
    a = tour[i - 1]
    c = tour[j + 1] if j + 1 < k else tour[0]
    ti, tj = tour[i], tour[j]
    old = D[a][ti] + (fwd[j] - fwd[i]) + D[tj][c]
    new = D[a][tj] + (bwd[j] - bwd[i]) + D[ti][c]
    return new - old


def two_opt(tour: list[int], D: list[list[float]], max_passes: int = 1000) -> list[int]:
    """2-opt local search. Keep reversing any segment that makes the tour
    shorter, until no single reversal helps (a "2-opt local optimum").

    The depot stays in position 0. Each pass checks O(k^2) segments, each in
    O(1) using prefix sums; after an improving move we rebuild the prefix
    sums in O(k). The number of passes has no good worst-case bound, but in
    practice it is small.
    """
    tour = list(tour)
    k = len(tour)
    if k < 4:
        return tour
    eps = 1e-9
    for _ in range(max_passes):
        improved = False
        fwd, bwd = _prefix_costs(tour, D)
        for i in range(1, k - 1):
            for j in range(i + 1, k):
                if reversal_delta(tour, D, i, j, fwd, bwd) < -eps:
                    tour[i:j + 1] = reversed(tour[i:j + 1])
                    fwd, bwd = _prefix_costs(tour, D)
                    improved = True
        if not improved:
            break
    return tour


def relocation_delta(tour, D, i, j, p) -> float:
    """Change in cost if we cut the segment tour[i..j] out and paste it,
    in the same direction, between tour[p] and the stop after it.
    p must lie outside i-1..j. Because the segment keeps its direction, its
    inside cost is unchanged, which is why this move suits one-way streets."""
    k = len(tour)
    a, c = tour[i - 1], tour[(j + 1) % k]
    ti, tj = tour[i], tour[j]
    x, y = tour[p], tour[(p + 1) % k]
    removed = D[a][ti] + D[tj][c] - D[a][c]
    added = D[x][ti] + D[tj][y] - D[x][y]
    return added - removed


def _relocate(tour, i, j, p):
    """Return a new tour with tour[i..j] moved to just after tour[p]."""
    seg = tour[i:j + 1]
    rest = tour[:i] + tour[j + 1:]
    anchor = tour[p]
    pos = rest.index(anchor) + 1
    return rest[:pos] + seg + rest[pos:]


def or_opt(tour: list[int], D: list[list[float]], max_seg: int = 3,
           max_passes: int = 1000) -> list[int]:
    """Or-opt local search (Or, 1976): move a run of 1..max_seg consecutive
    stops to a better place in the tour, keeping its direction. O(k^2) moves
    per pass, each priced in O(1)."""
    tour = list(tour)
    k = len(tour)
    if k < 4:
        return tour
    eps = 1e-9
    for _ in range(max_passes):
        improved = False
        for length in range(1, max_seg + 1):
            for i in range(1, k - length + 1):
                j = i + length - 1
                for p in range(k):
                    if i - 1 <= p <= j:
                        continue
                    if relocation_delta(tour, D, i, j, p) < -eps:
                        tour = _relocate(tour, i, j, p)
                        improved = True
                        break
        if not improved:
            break
    return tour


def local_search(tour: list[int], D: list[list[float]]) -> list[int]:
    """Alternate 2-opt and Or-opt until neither can improve the tour."""
    best = tour_cost(tour, D)
    while True:
        tour = or_opt(two_opt(tour, D), D)
        c = tour_cost(tour, D)
        if c >= best - 1e-9:
            return tour
        best = c


def simulated_annealing(tour: list[int], D: list[list[float]], iterations: int = 60000,
                        start_temp: float | None = None, end_fraction: float = 1e-3,
                        seed: int = 0) -> list[int]:
    """Randomized local search. Each step proposes a random move: half the
    time reversing a segment (2-opt move), half the time moving a short
    segment elsewhere (Or-opt move). Improvements are always accepted; a
    worse tour is accepted with probability exp(-delta / T), so early on
    (high T) the search can climb out of a local optimum. T shrinks
    geometrically each step.

    Defaults (start at one average leg, 60,000 steps, end at 0.1% of the
    start temperature) were picked with a small tuning experiment on
    12-stop instances; see bench/ and the report.

    Returns the best tour seen. With a fixed seed the run is reproducible.
    """
    rng = random.Random(seed)
    tour = list(tour)
    k = len(tour)
    if k < 4:
        return tour
    cost = tour_cost(tour, D)
    best, best_cost = list(tour), cost
    if start_temp is None:
        start_temp = cost / k             # about the length of an average leg
    # geometric cooling chosen so T ends at end_fraction * start_temp
    cooling = end_fraction ** (1.0 / iterations)
    T = start_temp
    fwd, bwd = _prefix_costs(tour, D)
    for _ in range(iterations):
        if rng.random() < 0.5:
            i = rng.randint(1, k - 2)
            j = rng.randint(i + 1, k - 1)
            delta = reversal_delta(tour, D, i, j, fwd, bwd)
            move = ("reverse", i, j)
        else:
            i = rng.randint(1, k - 1)
            j = min(k - 1, i + rng.randint(0, 2))
            p = rng.randrange(k)
            if i - 1 <= p <= j:
                T *= cooling
                continue
            delta = relocation_delta(tour, D, i, j, p)
            move = ("move", i, j, p)
        if delta < 0 or rng.random() < math.exp(-delta / max(T, 1e-12)):
            if move[0] == "reverse":
                tour[i:j + 1] = reversed(tour[i:j + 1])
            else:
                tour = _relocate(tour, i, j, move[3])
            cost += delta
            fwd, bwd = _prefix_costs(tour, D)
            if cost < best_cost - 1e-9:
                best, best_cost = list(tour), cost
        T *= cooling
    return best
