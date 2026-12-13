"""Tests for the live demo: the planning function and the local web server."""

import json
import re
import threading
import urllib.error
import urllib.request

import pytest

from routeplanner import demo, planner
from routeplanner.cli import main


def _drivable(g, path):
    return all(any(v == b for v, _ in g.adj[a]) for a, b in zip(path, path[1:]))


def test_sample_stops_snap_to_distinct_road_nodes(helsinki):
    s = demo.sample_stops(helsinki)
    assert s["names"][0] == "Central Station"
    assert len(s["stops"]) == len(set(s["stops"])) == len(s["names"])


def test_plan_small_job_uses_exact_answer(helsinki):
    stops = demo.sample_stops(helsinki)["stops"]
    r = demo.plan(helsinki, stops)
    assert r["exact"] and r["best"]["method"] == "heldkarp"
    exact = planner.plan_route(helsinki, stops, "heldkarp")
    greedy = planner.plan_route(helsinki, stops, "nearest")
    assert r["best"]["length_m"] == pytest.approx(exact.length_m, abs=0.1)
    assert r["quick"]["length_m"] == pytest.approx(greedy.length_m, abs=0.1)
    assert r["saving_pct"] == pytest.approx(100 * (1 - exact.length_m / greedy.length_m), abs=0.1)
    assert "shorter" in r["summary"] and "km" in r["summary"]
    for route in (r["quick"], r["best"]):
        assert route["path"][0] == route["path"][-1] == stops[0]
        assert _drivable(helsinki, route["path"])
        assert set(stops) <= set(route["path"])


def test_plan_big_job_uses_best_heuristic(helsinki):
    stops = planner.random_stops(helsinki, 20, seed=7)
    r = demo.plan(helsinki, stops)
    assert not r["exact"]
    assert "heldkarp" not in {m["method"] for m in r["methods"]}
    assert r["best"]["length_m"] <= min(m["length_m"] for m in r["methods"]) + 1e-9
    assert r["best"]["length_m"] <= r["quick"]["length_m"]
    assert _drivable(helsinki, r["best"]["path"])


@pytest.mark.parametrize("bad", [
    [], [5], [5, 5], [5, -1], [5, 10**6], [5, "7"], [5, True], "5,7", None,
    list(range(demo.MAX_STOPS + 1)),
])
def test_plan_rejects_bad_input(helsinki, bad):
    with pytest.raises(ValueError):
        demo.plan(helsinki, bad)


@pytest.fixture(scope="module")
def server():
    srv = demo.make_server(port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


# talk to the local server directly, even if the computer has a proxy configured
_open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def _get(url):
    with _open(url, timeout=10) as r:
        return r.status, r.headers.get("Content-Type"), r.read()


def _post(url, body: bytes):
    req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
    try:
        with _open(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_server_serves_page_and_map(server, helsinki):
    status, ctype, body = _get(server + "/")
    assert status == 200 and ctype.startswith("text/html")
    assert b"Plan route" in body
    status, _, body = _get(server + "/api/map")
    m = json.loads(body)
    assert len(m["lat"]) == len(m["lon"]) == helsinki.num_nodes
    assert m["num_edges"] == helsinki.num_edges
    assert 0 < len(m["segments"]) <= helsinki.num_edges
    assert m["depot"] == helsinki.nearest_node(*planner.DEPOT_LATLON)


def test_server_plan_endpoint(server, helsinki):
    stops = demo.sample_stops(helsinki)["stops"]
    status, r = _post(server + "/api/plan", json.dumps({"stops": stops}).encode())
    assert status == 200
    assert r["best"]["length_m"] < r["quick"]["length_m"]
    assert r["summary"].startswith("Improved route is")


def test_server_plan_endpoint_errors(server):
    assert _post(server + "/api/plan", b"not json")[0] == 400
    status, r = _post(server + "/api/plan", json.dumps({"stops": [3]}).encode())
    assert status == 400 and "depot" in r["error"]
    assert _post(server + "/api/nothing", b"{}")[0] == 404
    with pytest.raises(urllib.error.HTTPError):
        _get(server + "/missing")


def test_cli_has_demo_command():
    with pytest.raises(SystemExit) as e:
        main(["demo", "--help"])
    assert e.value.code == 0


def _page():
    return demo.PAGE.read_text(encoding="utf-8")


def test_page_works_offline():
    """The page loads nothing from the internet: no scripts, styles, fonts or map tiles."""
    page = _page()
    urls = set(re.findall(r"https?://[^\s\"'`)]+", page))
    assert urls <= {"http://www.w3.org/2000/svg"}
    assert not re.search(r"<script[^>]+src=|<link[^>]+href=|@import|url\(", page)


def test_page_has_steps_layers_and_results():
    page = _page()
    for step in ("Choose the stops", "Plan the route", "Compare the routes"):
        assert step in page
    layers = set(re.findall(r'data-layer="(\w+)"', page))
    assert layers == {"roads", "markers", "labels", "quick", "best", "badges"}
    for element in ("plan", "sample", "random", "clear", "headline", "quickBar", "bestBar",
                    "order", "methods", "replay", "loading", "zoomIn", "zoomOut", "fit"):
        assert f'id="{element}"' in page


def test_page_only_calls_endpoints_the_server_has(server):
    called = set(re.findall(r'fetch\("(/api/\w+)"', _page()))
    assert called == {"/api/map", "/api/sample", "/api/plan"}
    for path in called - {"/api/plan"}:
        assert _get(server + path)[0] == 200
