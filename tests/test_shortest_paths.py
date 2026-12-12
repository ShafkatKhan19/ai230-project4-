import random

import pytest

from conftest import random_graph
from routeplanner.graph import RoadGraph
from routeplanner.shortest_paths import (INF, SearchStats, astar, bellman_ford, dijkstra,
                                          distance_matrix, floyd_warshall, reconstruct_path)


def small_example():
    #   0 --4--> 1 --1--> 3
    #   |        ^
    #   1        2
    #   v        |
    #   2 -------+       (0->2->1->3 = 4 is shorter than 0->1->3 = 5)
    g = RoadGraph()
    for _ in range(4):
        g.add_node(0, 0)
    for u, v, w in [(0, 1, 4), (0, 2, 1), (2, 1, 2), (1, 3, 1)]:
        g.add_edge(u, v, w)
    return g


def test_dijkstra_small_example():
    g = small_example()
    dist, parent = dijkstra(g, 0)
    assert dist == [0, 3, 1, 4]
    assert reconstruct_path(parent, 0, 3) == [0, 2, 1, 3]


def test_unreachable_is_inf():
    g = small_example()
    dist, parent = dijkstra(g, 3)          # 3 has no outgoing edges
    assert dist[0] == INF
    assert reconstruct_path(parent, 3, 0) == []


@pytest.mark.parametrize("seed", range(10))
def test_dijkstra_matches_bellman_ford(seed):
    g = random_graph(60, 200, seed)
    for s in (0, 17, 42):
        d1, _ = dijkstra(g, s)
        d2, _ = bellman_ford(g, s)
        assert d1 == pytest.approx(d2)


@pytest.mark.parametrize("seed", range(5))
def test_floyd_warshall_matches_dijkstra(seed):
    g = random_graph(40, 120, seed)
    all_pairs = floyd_warshall(g)
    for s in range(g.num_nodes):
        d, _ = dijkstra(g, s)
        assert all_pairs[s] == pytest.approx(d)


def test_early_exit_gives_same_distances_for_targets():
    g = random_graph(80, 250, 3)
    full, _ = dijkstra(g, 0)
    targets = {5, 10, 70}
    stats = SearchStats()
    part, _ = dijkstra(g, 0, targets=targets, stats=stats)
    for t in targets:
        assert part[t] == pytest.approx(full[t])
    assert stats.settled <= g.num_nodes


def test_bellman_ford_detects_negative_cycle():
    g = RoadGraph()
    for _ in range(3):
        g.add_node(0, 0)
    g.add_edge(0, 1, 1)
    g.add_edge(1, 2, 1)
    g.adj[2].append((0, -5.0))   # bypass the non-negative check on purpose
    with pytest.raises(ValueError):
        bellman_ford(g, 0)


def test_path_length_equals_reported_distance(helsinki):
    rng = random.Random(0)
    for _ in range(20):
        s, t = rng.sample(range(helsinki.num_nodes), 2)
        dist, parent = dijkstra(helsinki, s, targets={t})
        path = reconstruct_path(parent, s, t)
        total = sum(min(w for v, w in helsinki.adj[a] if v == b) for a, b in zip(path, path[1:]))
        assert total == pytest.approx(dist[t])


def test_astar_equals_dijkstra_and_settles_fewer_nodes(helsinki):
    rng = random.Random(1)
    fewer = 0
    for _ in range(50):
        s, t = rng.sample(range(helsinki.num_nodes), 2)
        sd, sa = SearchStats(), SearchStats()
        d, _ = dijkstra(helsinki, s, targets={t}, stats=sd)
        a, _ = astar(helsinki, s, t, stats=sa)
        assert a == pytest.approx(d[t])
        fewer += sa.settled <= sd.settled
    assert fewer >= 45   # A* should almost always do less work


def test_distance_matrix_diagonal_and_triangle(helsinki):
    stops = random.Random(2).sample(range(helsinki.num_nodes), 6)
    D, legs = distance_matrix(helsinki, stops)
    k = len(stops)
    for i in range(k):
        assert D[i][i] == 0
        for j in range(k):
            assert legs[i][j][0] == stops[i] and legs[i][j][-1] == stops[j]
            for m in range(k):
                # shortest-path distances always satisfy the triangle inequality
                assert D[i][j] <= D[i][m] + D[m][j] + 1e-6


def test_straight_line_never_longer_than_a_road_segment(helsinki):
    """A*'s estimate is only consistent if every road segment is at least as
    long as the straight line between its ends. The dataset rounds lengths
    up to the centimeter to keep this true."""
    for u in range(helsinki.num_nodes):
        for v, w in helsinki.adj[u]:
            assert w >= helsinki.straight_line_m(u, v)
