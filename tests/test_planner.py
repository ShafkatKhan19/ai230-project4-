import pytest

from routeplanner import planner, tsp
from routeplanner.cli import main
from routeplanner.shortest_paths import distance_matrix


def test_random_stops_are_distinct_and_start_at_depot(helsinki):
    stops = planner.random_stops(helsinki, 8, seed=1)
    assert len(set(stops)) == 9
    assert stops[0] == helsinki.nearest_node(*planner.DEPOT_LATLON)


def test_route_path_is_drivable_and_closed(helsinki):
    stops = planner.random_stops(helsinki, 7, seed=2)
    plan = planner.plan_route(helsinki, stops, "oropt")
    assert plan.path[0] == plan.path[-1] == stops[0]
    for a, b in zip(plan.path, plan.path[1:]):
        assert any(v == b for v, _ in helsinki.adj[a]), "route uses a road that does not exist"
    # every stop appears on the route
    assert set(stops) <= set(plan.path)
    # the route length equals the sum of the road segments driven
    driven = sum(min(w for v, w in helsinki.adj[a] if v == b) for a, b in zip(plan.path, plan.path[1:]))
    assert driven == pytest.approx(plan.length_m)


def test_exact_methods_agree_and_heuristics_are_not_better(helsinki):
    stops = planner.random_stops(helsinki, 8, seed=3)
    matrix = distance_matrix(helsinki, stops)
    hk = planner.plan_route(helsinki, stops, "heldkarp", matrix=matrix)
    bf = planner.plan_route(helsinki, stops, "brute", matrix=matrix)
    assert hk.length_m == pytest.approx(bf.length_m)
    for m in ("nearest", "2opt", "oropt", "anneal"):
        p = planner.plan_route(helsinki, stops, m, matrix=matrix)
        assert p.length_m >= hk.length_m - 1e-6
        assert tsp.is_valid_tour(p.order, len(stops))


def test_exact_method_refuses_large_instances(helsinki):
    stops = planner.random_stops(helsinki, 20, seed=0)
    with pytest.raises(ValueError):
        planner.plan_route(helsinki, stops, "heldkarp")


def test_unknown_method_rejected():
    with pytest.raises(ValueError):
        planner.solve_order([[0, 1], [1, 0]], "magic")


def test_cli_plan_runs(capsys):
    main(["plan", "--deliveries", "6", "--seed", "1"])
    out = capsys.readouterr().out
    assert "heldkarp" in out and "0.00%" in out


def test_cli_info_and_path(capsys):
    main(["info"])
    main(["path", "--seed", "2"])
    out = capsys.readouterr().out
    assert "one-way segments" in out and "same answer: True" in out


def test_cli_plan_from_stops_file(tmp_path, capsys):
    f = tmp_path / "stops.csv"
    f.write_text("name,lat,lon\nDepot,60.1710,24.9414\nA,60.1686,24.9417\nB,60.1675,24.9460\nC,60.1705,24.9480\n")
    main(["plan", "--stops-file", str(f)])
    out = capsys.readouterr().out
    assert "3 deliveries" in out and "Depot ->" in out and out.strip().endswith("-> Depot")
