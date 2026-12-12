import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from routeplanner import planner  # noqa: E402
from routeplanner.graph import RoadGraph  # noqa: E402


def random_graph(n: int, extra_edges: int, seed: int) -> RoadGraph:
    """Random directed graph that is strongly connected: a directed cycle
    through all nodes plus random extra edges."""
    rng = random.Random(seed)
    g = RoadGraph()
    for _ in range(n):
        g.add_node(rng.uniform(0, 0.01), rng.uniform(0, 0.01))
    order = list(range(n))
    rng.shuffle(order)
    for a, b in zip(order, order[1:] + order[:1]):
        g.add_edge(a, b, rng.uniform(1, 100))
    for _ in range(extra_edges):
        u, v = rng.randrange(n), rng.randrange(n)
        if u != v:
            g.add_edge(u, v, rng.uniform(1, 100))
    return g


def random_matrix(k: int, seed: int, symmetric: bool = False):
    rng = random.Random(seed)
    D = [[0.0] * k for _ in range(k)]
    for i in range(k):
        for j in range(k):
            if i != j:
                D[i][j] = rng.uniform(1, 100)
    if symmetric:
        for i in range(k):
            for j in range(i):
                D[i][j] = D[j][i]
    return D


@pytest.fixture(scope="session")
def helsinki():
    return planner.load_helsinki()
