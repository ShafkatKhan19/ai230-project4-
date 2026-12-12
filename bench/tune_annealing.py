"""The small tuning run used to pick simulated annealing's temperature schedule.

    python bench/tune_annealing.py

15 instances of 12 deliveries (13 stops with the depot), seeds 0..14. These
are different instances from the ones in run_benchmarks.py (which use seeds
of the form 1000 * stops + n), so the tuning does not leak into the results.
For each starting temperature (a fraction of one average leg) and step
count, prints mean gap %, worst gap %, number solved optimally, and seconds.
"""

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from routeplanner import planner, tsp  # noqa: E402
from routeplanner.shortest_paths import distance_matrix  # noqa: E402

g = planner.load_helsinki()
instances = []
for seed in range(15):
    D, _ = distance_matrix(g, planner.random_stops(g, 12, seed))
    instances.append((D, tsp.held_karp(D)[1]))

print(f"{'start temp':>12}{'steps':>8}{'mean gap %':>12}{'worst %':>9}{'optimal':>9}{'seconds':>9}")
for frac in (0.05, 0.3, 1.0):
    for steps in (20000, 60000):
        gaps, t0 = [], time.perf_counter()
        for D, opt in instances:
            start = tsp.local_search(tsp.nearest_neighbor(D), D)
            T0 = frac * tsp.tour_cost(start, D) / len(D)
            tour = tsp.simulated_annealing(start, D, iterations=steps, start_temp=T0, seed=0)
            tour = tsp.local_search(tour, D)
            gaps.append(100 * (tsp.tour_cost(tour, D) / opt - 1))
        print(f"{frac:>12}{steps:>8}{statistics.mean(gaps):>12.2f}{max(gaps):>9.1f}"
              f"{sum(x < 1e-6 for x in gaps):>9}{time.perf_counter() - t0:>9.1f}")
