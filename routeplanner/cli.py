"""Command-line interface.

  python -m routeplanner info
  python -m routeplanner plan --deliveries 10 --seed 4
  python -m routeplanner plan --deliveries 40 --methods nearest 2opt anneal --map route.png
  python -m routeplanner plan --stops-file data/sample_stops.csv
  python -m routeplanner path --seed 1          # Dijkstra vs A* on one random trip
  python -m routeplanner demo                   # live demo in the browser
"""

from __future__ import annotations

import argparse
import sys
import random
import time

from . import planner
from .shortest_paths import SearchStats, astar, dijkstra, distance_matrix


def cmd_info(args) -> None:
    g = planner.load_helsinki()
    one_way = sum(1 for u in range(g.num_nodes) for v, _ in g.adj[u]
                  if all(x != u for x, _ in g.adj[v]))
    print("Road network: central Helsinki (OpenStreetMap)")
    print(f"  intersections / road points : {g.num_nodes}")
    print(f"  directed road segments      : {g.num_edges}")
    print(f"  one-way segments            : {one_way}")
    print(f"  total road length           : {sum(w for a in g.adj for _, w in a) / 1000:.1f} km (counting each direction)")


def cmd_path(args) -> None:
    g = planner.load_helsinki()
    rng = random.Random(args.seed)
    s, t = rng.sample(range(g.num_nodes), 2)
    st_d, st_a = SearchStats(), SearchStats()
    t0 = time.perf_counter()
    dist, _ = dijkstra(g, s, targets={t}, stats=st_d)
    t1 = time.perf_counter()
    d_astar, _ = astar(g, s, t, stats=st_a)
    t2 = time.perf_counter()
    print(f"Trip from node {s} to node {t}  (straight line {g.straight_line_m(s, t):.0f} m)")
    print(f"  Dijkstra : {dist[t]:8.1f} m   settled {st_d.settled:5d} nodes   {1000 * (t1 - t0):6.2f} ms")
    print(f"  A*       : {d_astar:8.1f} m   settled {st_a.settled:5d} nodes   {1000 * (t2 - t1):6.2f} ms")
    print("  same answer:", abs(dist[t] - d_astar) < 1e-6)


def read_stops_file(g, path):
    """CSV with columns name,lat,lon; the first row is the depot. Each point
    is snapped to its nearest road node."""
    import csv
    from .graph import haversine_m
    stops, names = [], []
    try:
        # utf-8-sig also reads files that Excel saved as "CSV UTF-8" (with a BOM)
        f = open(path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise SystemExit(f"could not open {path}: {e.strerror}")
    with f:
        reader = csv.DictReader(f)
        fields = {(c or "").strip().lower() for c in (reader.fieldnames or [])}
        if not {"name", "lat", "lon"} <= fields:
            raise SystemExit(f"{path} needs a header row with the columns name,lat,lon")
        for line, raw in enumerate(reader, start=2):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
            try:
                lat, lon = float(row["lat"]), float(row["lon"])
            except ValueError:
                raise SystemExit(f"{path}, line {line}: lat and lon must be numbers")
            name = row["name"] or f"row {line}"
            node = g.nearest_node(lat, lon)
            snap = haversine_m(lat, lon, g.lat[node], g.lon[node])
            if node in stops:
                print(f"  note: {name} snaps to the same road point as an earlier stop; skipped")
                continue
            if snap > 150:
                print(f"  note: {name} is {snap:.0f} m from the nearest mapped road")
            stops.append(node)
            names.append(name)
    if len(stops) < 2:
        raise SystemExit("need a depot and at least one delivery")
    return stops, names


def cmd_plan(args) -> None:
    g = planner.load_helsinki()
    names = None
    if args.stops_file:
        stops, names = read_stops_file(g, args.stops_file)
        args.deliveries = len(stops) - 1
    else:
        if args.deliveries > g.num_nodes - 1:
            raise SystemExit(f"the map has {g.num_nodes} road points, so at most {g.num_nodes - 1} deliveries")
        stops = planner.random_stops(g, args.deliveries, args.seed)
    t0 = time.perf_counter()
    matrix = distance_matrix(g, stops)
    t_matrix = time.perf_counter() - t0
    k = len(stops)
    source = f"from {args.stops_file}" if args.stops_file else f"seed {args.seed}"
    print(f"Depot + {args.deliveries} deliveries on {g.num_nodes}-node road graph ({source})")
    print(f"Distance matrix: {k} Dijkstra runs, {1000 * t_matrix:.1f} ms\n")

    methods = args.methods
    if methods is None:   # sensible default: exact answer only when it is cheap
        methods = ["nearest", "2opt", "oropt", "anneal"] + (["heldkarp"] if k <= 13 else [])

    plans = []
    for m in methods:
        try:
            plans.append(planner.plan_route(g, stops, m, seed=args.seed, matrix=matrix))
        except ValueError as e:
            print(f"  skipping {m}: {e}")
    if not plans:
        raise SystemExit("none of the chosen methods can handle this many stops")
    optimum = next((p.length_m for p in plans if p.method in ("heldkarp", "brute")), None)

    print(f"{'method':<10}{'length (m)':>12}{'time (ms)':>12}{'gap vs optimal':>17}")
    for p in plans:
        gap = f"{100 * (p.length_m / optimum - 1):.2f}%" if optimum else "n/a"
        print(f"{p.method:<10}{p.length_m:>12.1f}{1000 * p.solve_seconds:>12.2f}{gap:>17}")

    best = min(plans, key=lambda p: p.length_m)
    print(f"\nBest route ({best.method}), stop order:")
    label = (lambda i: names[i]) if names else (lambda i: "depot" if i == 0 else f"stop {i}")
    print(f"  {label(0)} -> " + " -> ".join(label(i) for i in best.order[1:]) + f" -> {label(0)}")

    if args.map:
        try:
            from .plotting import plot_route
        except ImportError:
            raise SystemExit("--map needs matplotlib: run  python -m pip install -r requirements.txt")
        from pathlib import Path
        Path(args.map).resolve().parent.mkdir(parents=True, exist_ok=True)
        plot_route(g, best, args.map, title=f"{best.method}: {best.length_m / 1000:.2f} km")
        print(f"Map saved to {args.map}")


def cmd_demo(args) -> None:
    from .demo import run
    run(port=args.port, open_browser=not args.no_browser)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="routeplanner",
                                     description="Delivery route planner on a real road network")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("info", help="print road network statistics").set_defaults(func=cmd_info)

    p = sub.add_parser("path", help="compare Dijkstra and A* on one random trip")
    p.add_argument("--seed", type=int, default=1)
    p.set_defaults(func=cmd_path)

    p = sub.add_parser("plan", help="plan a delivery route")
    p.add_argument("--deliveries", type=int, default=10, help="number of delivery stops")
    p.add_argument("--seed", type=int, default=4, help="random seed for picking stops")
    p.add_argument("--methods", nargs="+", choices=planner.METHODS,
                   help="which ordering algorithms to run")
    p.add_argument("--stops-file", help="CSV of name,lat,lon (first row = depot) instead of random stops")
    p.add_argument("--map", help="save a PNG map of the best route (needs matplotlib)")
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("demo", help="live demo: plan routes on the map in your browser")
    p.add_argument("--port", type=int, default=8000, help="port for the local web page (default 8000)")
    p.add_argument("--no-browser", action="store_true", help="don't open the browser automatically")
    p.set_defaults(func=cmd_demo)

    # a Windows console or a redirected output may not be UTF-8; never crash on a stop's name
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    args = parser.parse_args(argv)
    if getattr(args, "deliveries", 1) < 1:
        parser.error("--deliveries must be at least 1")
    args.func(args)
