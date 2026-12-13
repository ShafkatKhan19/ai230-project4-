"""Live demo: a small local web page that plans routes on the Helsinki map.

    python -m routeplanner demo            # opens http://127.0.0.1:8000 in the browser
    python -m routeplanner demo --port 8080 --no-browser

Only the Python standard library is used (http.server, json, webbrowser).
The road network is drawn from data/ by the page itself, so it works with
no internet connection and no map tiles.

Endpoints
  GET  /            the demo page (demo_page.html)
  GET  /api/map     node coordinates, road segments, default depot
  GET  /api/sample  the stops in data/sample_stops.csv, snapped to roads
  POST /api/plan    {"stops": [node, node, ...]}  (first one is the depot)
                    -> quick guess (nearest neighbor) and improved route
"""

from __future__ import annotations

import csv
import json
import os
import threading
import time
import webbrowser
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import planner
from .graph import RoadGraph
from .shortest_paths import distance_matrix

PAGE = Path(__file__).with_name("demo_page.html")
SAMPLE_STOPS = planner.DATA_DIR / "sample_stops.csv"

MAX_STOPS = 31        # depot + 30 deliveries keeps every method well under a second
EXACT_MAX_STOPS = 13  # depot + 12 deliveries: Held-Karp takes about 30 ms

NAMES = {
    "nearest": "Quick guess (nearest neighbor)",
    "2opt": "Nearest neighbor + 2-opt",
    "oropt": "Nearest neighbor + 2-opt + Or-opt",
    "anneal": "Simulated annealing",
    "heldkarp": "Held-Karp (exact)",
}


@lru_cache(maxsize=1)
def graph() -> RoadGraph:
    return planner.load_helsinki()


def map_payload(g: RoadGraph) -> dict:
    """Everything the page needs to draw the road network."""
    seen, segments = set(), []
    for u in range(g.num_nodes):
        for v, _ in g.adj[u]:
            key = (min(u, v), max(u, v))
            if key not in seen:       # draw a two-way street once
                seen.add(key)
                segments.append(key)
    return {
        "lat": [round(x, 6) for x in g.lat],
        "lon": [round(x, 6) for x in g.lon],
        "segments": segments,
        "num_edges": g.num_edges,
        "depot": g.nearest_node(*planner.DEPOT_LATLON),
        "max_stops": MAX_STOPS,
        "exact_max_stops": EXACT_MAX_STOPS,
    }


def sample_stops(g: RoadGraph, path: Path = SAMPLE_STOPS) -> dict:
    """data/sample_stops.csv snapped to road nodes (first row is the depot)."""
    nodes, names = [], []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            node = g.nearest_node(float(row["lat"]), float(row["lon"]))
            if node not in nodes:
                nodes.append(node)
                names.append(row["name"])
    return {"stops": nodes, "names": names}


def _route(p: planner.RoutePlan) -> dict:
    return {
        "method": p.method,
        "name": NAMES[p.method],
        "length_m": round(p.length_m, 1),
        "order": p.order,
        "path": p.path,
    }


def plan(g: RoadGraph, stops: list[int]) -> dict:
    """Plan the quick guess and the improved route for `stops` (depot first).

    The improved route is Held-Karp's exact answer when the job is small
    enough, otherwise simulated annealing. Raises ValueError on bad input.
    """
    if not isinstance(stops, list) or not all(isinstance(s, int) and not isinstance(s, bool) for s in stops):
        raise ValueError("stops must be a list of road node numbers")
    if len(stops) < 2:
        raise ValueError("place a depot and at least one delivery stop")
    if len(stops) > MAX_STOPS:
        raise ValueError(f"at most {MAX_STOPS - 1} delivery stops in the demo")
    if len(set(stops)) != len(stops):
        raise ValueError("two stops are on the same road point")
    if any(s < 0 or s >= g.num_nodes for s in stops):
        raise ValueError("a stop is not on the map")

    t0 = time.perf_counter()
    matrix = distance_matrix(g, stops)
    matrix_ms = 1000 * (time.perf_counter() - t0)

    exact = len(stops) <= EXACT_MAX_STOPS
    methods = ["nearest", "2opt", "oropt", "anneal"] + (["heldkarp"] if exact else [])
    plans = {m: planner.plan_route(g, stops, m, seed=0, matrix=matrix) for m in methods}

    quick = plans["nearest"]
    # on a tie, credit the stronger method (later in the list)
    best = plans["heldkarp"] if exact else min(reversed(plans.values()), key=lambda p: round(p.length_m, 1))
    saving = 100 * (1 - best.length_m / quick.length_m) if quick.length_m > 0 else 0.0

    km = lambda m: f"{m / 1000:.1f} km" if m >= 1000 else f"{m:.0f} m"
    if round(saving) >= 1:
        summary = f"Improved route is {saving:.0f}% shorter: {km(best.length_m)} vs {km(quick.length_m)}"
    else:
        summary = f"The quick guess was already as good as it gets: {km(best.length_m)}"
    if exact:
        note = "Checked exactly with Held-Karp: no shorter order exists."
    else:
        note = (f"Too many stops to check every order, so this is the best of the "
                f"heuristics ({NAMES[best.method]}).")

    return {
        "stops": stops,
        "exact": exact,
        "quick": _route(quick),
        "best": _route(best),
        "saving_pct": round(saving, 1),
        "summary": summary,
        "note": note,
        "matrix_ms": round(matrix_ms, 1),
        "methods": [
            {"method": m, "name": NAMES[m], "length_m": round(p.length_m, 1),
             "ms": round(1000 * p.solve_seconds, 2)}
            for m, p in plans.items()
        ],
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "routeplanner-demo"

    def log_message(self, fmt, *args):   # keep the terminal quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj) -> None:
        self._send(code, json.dumps(obj, separators=(",", ":")).encode("utf-8"), "application/json")

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif path == "/api/map":
            self._json(200, map_payload(graph()))
        elif path == "/api/sample":
            self._json(200, sample_stops(graph()))
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/api/plan":
            self._json(404, {"error": "not found"})
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 100_000:
                raise ValueError("request too large")
            body = json.loads(self.rfile.read(n) or b"{}")
            stops = body.get("stops") if isinstance(body, dict) else None
            self._json(200, plan(graph(), stops))
        except (ValueError, json.JSONDecodeError) as e:
            self._json(400, {"error": str(e)})


class DemoServer(ThreadingHTTPServer):
    # On Windows, SO_REUSEADDR lets two programs share a port, so a busy port
    # would not be noticed. Leave it off there so we move on to the next port.
    allow_reuse_address = os.name != "nt"

    def handle_error(self, request, client_address):
        # a browser closing a connection early is normal; don't print a traceback
        import sys
        if isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)


def make_server(port: int = 8000, tries: int = 20) -> ThreadingHTTPServer:
    """Bind to 127.0.0.1 on `port`, or the next free port. Port 0 = any free port."""
    last = None
    for p in ([0] if port == 0 else range(port, port + tries)):
        try:
            return DemoServer(("127.0.0.1", p), Handler)
        except OSError as e:
            last = e
    raise SystemExit(f"could not find a free port near {port}: {last}")


def run(port: int = 8000, open_browser: bool = True) -> None:
    g = graph()   # load the map before the browser asks for it
    server = make_server(port)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Route planner demo: {g.num_nodes} road points loaded")
    print(f"Open {url} in your browser (it should open by itself)")
    print("Press Ctrl+C here to stop the demo.")
    if open_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDemo stopped.")
    finally:
        server.server_close()
