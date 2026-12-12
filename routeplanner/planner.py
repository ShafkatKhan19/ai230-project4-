"""Glue code: road graph + stops -> planned delivery route.

Pipeline
  1. snap each delivery address to its nearest road node
  2. build the stop-to-stop road distance matrix with Dijkstra (graph part)
  3. order the stops by solving a TSP on that matrix (the NP-hard part)
  4. stitch the shortest-path legs together into one drivable route
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import tsp
from .graph import RoadGraph
from .shortest_paths import distance_matrix

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

# Depot: Helsinki Central Station, inside the map area.
DEPOT_LATLON = (60.1710, 24.9414)

METHODS = ("nearest", "2opt", "oropt", "anneal", "heldkarp", "brute")
EXACT_LIMIT = {"heldkarp": 16, "brute": 10}   # biggest number of stops (incl. depot) we allow


def load_helsinki() -> RoadGraph:
    return RoadGraph.load_csv(DATA_DIR / "helsinki_nodes.csv", DATA_DIR / "helsinki_edges.csv")


def random_stops(g: RoadGraph, n_deliveries: int, seed: int) -> list[int]:
    """Depot node first, then `n_deliveries` distinct random road nodes."""
    depot = g.nearest_node(*DEPOT_LATLON)
    rng = random.Random(seed)
    candidates = [u for u in range(g.num_nodes) if u != depot]
    return [depot, *rng.sample(candidates, n_deliveries)]


def solve_order(D: list[list[float]], method: str, seed: int = 0) -> list[int]:
    """Return a tour (list of stop indices starting at 0) using `method`."""
    k = len(D)
    if method in EXACT_LIMIT and k > EXACT_LIMIT[method]:
        raise ValueError(f"{method} is exponential; use at most {EXACT_LIMIT[method] - 1} deliveries")
    if method == "nearest":
        return tsp.nearest_neighbor(D)
    if method == "2opt":
        return tsp.two_opt(tsp.nearest_neighbor(D), D)
    if method == "oropt":       # 2-opt and Or-opt together
        return tsp.local_search(tsp.nearest_neighbor(D), D)
    if method == "anneal":      # annealing from the local-search tour, then polish
        start = tsp.local_search(tsp.nearest_neighbor(D), D)
        return tsp.local_search(tsp.simulated_annealing(start, D, seed=seed), D)
    if method == "heldkarp":
        return tsp.held_karp(D)[0]
    if method == "brute":
        return tsp.brute_force(D)[0]
    raise ValueError(f"unknown method {method!r}; choose from {METHODS}")


@dataclass
class RoutePlan:
    method: str
    stops: list[int]                 # graph node ids, stops[0] is the depot
    order: list[int]                 # visiting order as indices into stops
    length_m: float
    solve_seconds: float
    path: list[int] = field(default_factory=list)   # full node-by-node route

    @property
    def visit_sequence(self) -> list[int]:
        """Graph node ids in visiting order, ending back at the depot."""
        return [self.stops[i] for i in self.order] + [self.stops[0]]


def plan_route(g: RoadGraph, stops: list[int], method: str = "2opt", seed: int = 0,
               matrix=None) -> RoutePlan:
    """Plan a route through `stops` (depot first). Pass a precomputed
    (D, legs) as `matrix` to avoid rebuilding it for every method."""
    D, legs = matrix if matrix is not None else distance_matrix(g, stops)
    t0 = time.perf_counter()
    order = solve_order(D, method, seed)
    elapsed = time.perf_counter() - t0
    # stitch legs: each leg's first node equals the previous leg's last node
    closed = order + [order[0]]
    path = [stops[order[0]]]
    for a, b in zip(closed, closed[1:]):
        path.extend(legs[a][b][1:])
    return RoutePlan(method, stops, order, tsp.tour_cost(order, D), elapsed, path)
