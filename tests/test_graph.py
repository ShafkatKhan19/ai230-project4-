import pytest

from routeplanner.graph import RoadGraph, haversine_m, largest_scc, strongly_connected_components


def test_haversine_known_distance():
    # one degree of latitude is about 111.2 km
    assert haversine_m(0, 0, 1, 0) == pytest.approx(111_195, rel=1e-3)
    assert haversine_m(60.17, 24.94, 60.17, 24.94) == 0


def test_negative_edge_rejected():
    g = RoadGraph()
    a, b = g.add_node(0, 0), g.add_node(0, 0)
    with pytest.raises(ValueError):
        g.add_edge(a, b, -1)


def test_scc_on_small_example():
    # 0 <-> 1 -> 2 <-> 3, and 4 alone
    g = RoadGraph()
    for _ in range(5):
        g.add_node(0, 0)
    for u, v in [(0, 1), (1, 0), (1, 2), (2, 3), (3, 2)]:
        g.add_edge(u, v, 1)
    comps = sorted(sorted(c) for c in strongly_connected_components(g))
    assert comps == [[0, 1], [2, 3], [4]]


def test_largest_scc_keeps_only_mutually_reachable_nodes():
    g = RoadGraph()
    for _ in range(4):
        g.add_node(0, 0)
    for u, v in [(0, 1), (1, 2), (2, 0), (2, 3)]:    # 3 is a dead end
        g.add_edge(u, v, 1)
    sub = largest_scc(g)
    assert sub.num_nodes == 3
    assert sub.num_edges == 3


def test_csv_round_trip(tmp_path):
    g = RoadGraph()
    a = g.add_node(60.1, 24.9, 111)
    b = g.add_node(60.2, 25.0, 222)
    g.add_edge(a, b, 12.5)
    g.save_csv(tmp_path / "n.csv", tmp_path / "e.csv")
    h = RoadGraph.load_csv(tmp_path / "n.csv", tmp_path / "e.csv")
    assert h.num_nodes == 2 and h.adj[0] == [(1, 12.5)] and h.osm_id == [111, 222]


def test_helsinki_graph_is_strongly_connected(helsinki):
    comps = strongly_connected_components(helsinki)
    assert len(comps) == 1
    assert helsinki.num_nodes > 1000


def test_helsinki_has_one_way_streets(helsinki):
    # at least some edges u->v without a v->u partner
    one_way = sum(1 for u in range(helsinki.num_nodes) for v, _ in helsinki.adj[u]
                  if all(x != u for x, _ in helsinki.adj[v]))
    assert one_way > 0
