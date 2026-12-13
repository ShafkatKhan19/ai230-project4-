"""Run every experiment in the report and write tables and plots to results/.

    python bench/run_benchmarks.py          # full run, a few minutes
    python bench/run_benchmarks.py --quick  # smaller version for a smoke test

All randomness is seeded, so the numbers are reproducible. Times depend on
the machine; the report lists the machine used.
"""

from __future__ import annotations

import argparse
import csv
import platform
import random
import statistics
import sys
import time
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from routeplanner import planner, tsp  # noqa: E402
from routeplanner.graph import RoadGraph, largest_scc  # noqa: E402
from routeplanner.shortest_paths import (SearchStats, astar, bellman_ford, dijkstra,  # noqa: E402
                                          distance_matrix, floyd_warshall)

OUT = ROOT / "results"
HEURISTICS = ["nearest", "2opt", "oropt", "anneal"]
LABEL = {"nearest": "Nearest neighbor", "2opt": "NN + 2-opt", "oropt": "NN + 2-opt + Or-opt",
         "anneal": "Simulated annealing", "heldkarp": "Held-Karp (exact)", "brute": "Brute force"}


def timed(fn, *args, **kw):
    t0 = time.perf_counter()
    out = fn(*args, **kw)
    return out, time.perf_counter() - t0


def write_csv(name, header, rows):
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def md_table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# E1: Dijkstra vs A* vs Bellman-Ford on the real map
# ---------------------------------------------------------------------------
def exp_shortest_paths(g, pairs):
    rng = random.Random(11)
    rows = []
    for _ in range(pairs):
        s, t = rng.sample(range(g.num_nodes), 2)
        sd, sa = SearchStats(), SearchStats()
        (d, _), td = timed(dijkstra, g, s, {t}, sd)
        (a, _), ta = timed(astar, g, s, t, sa)
        assert abs(d[t] - a) < 1e-6
        rows.append((s, t, round(d[t], 1), sd.settled, sa.settled, td * 1000, ta * 1000))
    write_csv("e1_dijkstra_vs_astar.csv",
              ["source", "target", "distance_m", "dijkstra_settled", "astar_settled",
               "dijkstra_ms", "astar_ms"], rows)
    # full single-source runs: Dijkstra vs Bellman-Ford
    srcs = rng.sample(range(g.num_nodes), 20)
    td = statistics.mean(timed(dijkstra, g, s)[1] for s in srcs) * 1000
    tb = statistics.mean(timed(bellman_ford, g, s)[1] for s in srcs) * 1000
    summary = {
        "pairs": pairs,
        "dij_settled": statistics.mean(r[3] for r in rows),
        "astar_settled": statistics.mean(r[4] for r in rows),
        "dij_ms": statistics.mean(r[5] for r in rows),
        "astar_ms": statistics.mean(r[6] for r in rows),
        "full_dijkstra_ms": td, "bellman_ford_ms": tb,
    }
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.scatter([r[2] for r in rows], [r[3] for r in rows], s=10, label="Dijkstra")
    ax.scatter([r[2] for r in rows], [r[4] for r in rows], s=10, label="A*")
    ax.set_xlabel("shortest-path distance (m)")
    ax.set_ylabel("nodes settled")
    ax.set_title("Work done per query on the Helsinki map")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "e1_dijkstra_vs_astar.png", dpi=150)
    plt.close(fig)
    return summary


# ---------------------------------------------------------------------------
# E2: all-pairs: Floyd-Warshall vs repeated Dijkstra, plus Dijkstra scaling
# ---------------------------------------------------------------------------
def bfs_ball(g, start, size):
    """First `size` nodes reached by BFS from start (ignoring direction)."""
    und = [set() for _ in range(g.num_nodes)]
    for u in range(g.num_nodes):
        for v, _ in g.adj[u]:
            und[u].add(v)
            und[v].add(u)
    seen, q, order = {start}, deque([start]), []
    while q and len(order) < size:
        u = q.popleft()
        order.append(u)
        for v in und[u]:
            if v not in seen:
                seen.add(v)
                q.append(v)
    return set(order)


def grid_graph(side, seed):
    """side x side street grid, two-way streets, random block lengths 50-150 m."""
    rng = random.Random(seed)
    g = RoadGraph()
    for r in range(side):
        for c in range(side):
            g.add_node(r * 0.001, c * 0.002)
    for r in range(side):
        for c in range(side):
            u = r * side + c
            for v in ([u + 1] if c + 1 < side else []) + ([u + side] if r + 1 < side else []):
                w = rng.uniform(50, 150)
                g.add_edge(u, v, w)
                g.add_edge(v, u, w)
    return g


def exp_all_pairs(g, sizes, grid_sides):
    rows = []
    for size in sizes:
        sub = largest_scc(g.induced_subgraph(bfs_ball(g, 0, size)))
        fw, t_fw = timed(floyd_warshall, sub)
        t0 = time.perf_counter()
        for s in range(sub.num_nodes):
            d, _ = dijkstra(sub, s)
            assert all(abs(a - b) < 1e-6 for a, b in zip(d, fw[s]))
        t_dij = time.perf_counter() - t0
        rows.append((sub.num_nodes, sub.num_edges, round(t_fw, 3), round(t_dij, 3)))
    # the whole map once, for the headline comparison in the report
    _, t_fw = timed(floyd_warshall, g)
    t0 = time.perf_counter()
    for s in range(g.num_nodes):
        dijkstra(g, s)
    rows.append((g.num_nodes, g.num_edges, round(t_fw, 3), round(time.perf_counter() - t0, 3)))
    write_csv("e2_all_pairs.csv", ["nodes", "edges", "floyd_warshall_s", "repeated_dijkstra_s"], rows)

    grid_rows = []
    for side in grid_sides:
        gg = grid_graph(side, side)
        t = statistics.median(timed(dijkstra, gg, s)[1] for s in (0, gg.num_nodes // 2, gg.num_nodes - 1))
        grid_rows.append((gg.num_nodes, gg.num_edges, round(t * 1000, 2)))
    write_csv("e2_dijkstra_grid_scaling.csv", ["nodes", "edges", "dijkstra_ms"], grid_rows)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    ax = axes[0]
    ax.plot([r[0] for r in rows], [r[2] for r in rows], "o-", label="Floyd-Warshall  O(V^3)")
    ax.plot([r[0] for r in rows], [r[3] for r in rows], "s-", label="V x Dijkstra  O(V E log V)")
    ax.set_xlabel("nodes in subgraph")
    ax.set_ylabel("seconds for all pairs")
    ax.set_title("All-pairs shortest paths (Helsinki subgraphs)")
    ax.legend()
    ax = axes[1]
    ax.plot([r[0] for r in grid_rows], [r[2] for r in grid_rows], "o-")
    ax.set_xlabel("nodes (synthetic street grid)")
    ax.set_ylabel("ms per single-source Dijkstra")
    ax.set_title("Dijkstra scaling")
    fig.tight_layout()
    fig.savefig(OUT / "e2_all_pairs_and_scaling.png", dpi=150)
    plt.close(fig)
    return rows, grid_rows


# ---------------------------------------------------------------------------
# E3: optimality gap of the heuristics against Held-Karp
# ---------------------------------------------------------------------------
def exp_gap(g, sizes, instances):
    rows = []
    worst = None
    for k in sizes:
        for inst in range(instances):
            seed = 1000 * k + inst
            stops = planner.random_stops(g, k - 1, seed)
            D, _ = distance_matrix(g, stops)
            (_, opt), t_hk = timed(tsp.held_karp, D)
            row = [k, inst, round(opt, 1), round(t_hk * 1000, 2)]
            for m in HEURISTICS:
                tour, t = timed(planner.solve_order, D, m, 0)
                gap = 100 * (tsp.tour_cost(tour, D) / opt - 1)
                row += [round(gap, 3), round(t * 1000, 3)]
                if m == "oropt" and (worst is None or gap > worst[0]):
                    worst = (gap, k, seed)
            rows.append(row)
    header = ["stops_incl_depot", "instance", "optimal_m", "heldkarp_ms"]
    for m in HEURISTICS:
        header += [f"{m}_gap_pct", f"{m}_ms"]
    write_csv("e3_optimality_gap.csv", header, rows)

    table = []
    for k in sizes:
        rs = [r for r in rows if r[0] == k]
        line = [k]
        for idx, m in enumerate(HEURISTICS):
            gaps = [r[4 + 2 * idx] for r in rs]
            line.append(f"{statistics.mean(gaps):.2f} / {max(gaps):.1f} / {sum(x < 1e-6 for x in gaps)}")
        table.append(line)
    fig, ax = plt.subplots(figsize=(7, 4))
    for idx, m in enumerate(HEURISTICS):
        ax.plot(sizes, [statistics.mean(r[4 + 2 * idx] for r in rows if r[0] == k) for k in sizes],
                "o-", label=LABEL[m])
    ax.set_xlabel("stops (including depot)")
    ax.set_ylabel("mean gap above optimal (%)")
    ax.set_title(f"Heuristic quality vs Held-Karp ({instances} instances per size)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "e3_optimality_gap.png", dpi=150)
    plt.close(fig)
    return table, worst, rows


# ---------------------------------------------------------------------------
# E4: running time as the number of stops grows
# ---------------------------------------------------------------------------
def exp_runtime(g, exact_sizes, brute_sizes, heur_sizes):
    exact_rows = []
    for k in exact_sizes:
        D, _ = distance_matrix(g, planner.random_stops(g, k - 1, 77 + k))
        _, t_hk = timed(tsp.held_karp, D)
        t_bf = timed(tsp.brute_force, D)[1] if k in brute_sizes else None
        exact_rows.append((k, round(t_hk, 4), None if t_bf is None else round(t_bf, 4)))
    write_csv("e4_exact_runtime.csv", ["stops", "heldkarp_s", "brute_force_s"], exact_rows)

    heur_rows = []
    for k in heur_sizes:
        stops = planner.random_stops(g, k - 1, 500 + k)
        (D, _), t_matrix = timed(distance_matrix, g, stops)
        row = [k, round(t_matrix, 4)]
        costs = {}
        for m in HEURISTICS:
            tour, t = timed(planner.solve_order, D, m, 0)
            costs[m] = tsp.tour_cost(tour, D)
            row.append(round(t, 4))
        best = min(costs.values())
        row += [round(100 * (costs[m] / best - 1), 2) for m in HEURISTICS]
        heur_rows.append(row)
    write_csv("e4_heuristic_runtime.csv",
              ["stops", "matrix_s"] + [f"{m}_s" for m in HEURISTICS] +
              [f"{m}_pct_above_best" for m in HEURISTICS], heur_rows)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    ax = axes[0]
    ax.semilogy([r[0] for r in exact_rows], [r[1] for r in exact_rows], "o-", label="Held-Karp")
    bf = [r for r in exact_rows if r[2] is not None]
    ax.semilogy([r[0] for r in bf], [r[2] for r in bf], "s-", label="Brute force")
    ax.set_xlabel("stops (including depot)")
    ax.set_ylabel("seconds (log scale)")
    ax.set_title("Exact TSP: exponential growth")
    ax.legend()
    ax = axes[1]
    for idx, m in enumerate(HEURISTICS):
        ax.plot([r[0] for r in heur_rows], [r[2 + idx] for r in heur_rows], "o-", label=LABEL[m])
    ax.plot([r[0] for r in heur_rows], [r[1] for r in heur_rows], "k--", label="distance matrix")
    ax.set_xlabel("stops (including depot)")
    ax.set_ylabel("seconds")
    ax.set_title("Heuristics: polynomial time")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "e4_runtime.png", dpi=150)
    plt.close(fig)
    return exact_rows, heur_rows


# ---------------------------------------------------------------------------
# E5: why plain 2-opt struggles here: one-way streets
# ---------------------------------------------------------------------------
def exp_one_way(g, k, instances):
    """Same stops, two versions of the distance matrix: the real (asymmetric)
    one, and a symmetric one where each pair gets the average of both
    directions. If 2-opt's weakness comes from one-way streets, its gap
    should shrink on the symmetric version."""
    out = {"asym": [], "sym": []}
    for inst in range(instances):
        D, _ = distance_matrix(g, planner.random_stops(g, k - 1, 9000 + inst))
        S = [[(D[i][j] + D[j][i]) / 2 for j in range(k)] for i in range(k)]
        for name, M in (("asym", D), ("sym", S)):
            opt = tsp.held_karp(M)[1]
            c = tsp.tour_cost(tsp.two_opt(tsp.nearest_neighbor(M), M), M)
            out[name].append(100 * (c / opt - 1))
    return {n: (statistics.mean(v), max(v), sum(x < 1e-6 for x in v)) for n, v in out.items()}


def plot_demo_route(g):
    stops = planner.random_stops(g, 12, 5)
    m = distance_matrix(g, stops)
    from routeplanner.plotting import plot_route
    for method in ("nearest", "heldkarp"):
        p = planner.plan_route(g, stops, method, matrix=m)
        plot_route(g, p, OUT / f"demo_route_{method}.png",
                   title=f"{LABEL[method]}: {p.length_m / 1000:.2f} km")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    g = planner.load_helsinki()
    q = args.quick

    print("E1 shortest paths ...")
    e1 = exp_shortest_paths(g, 50 if q else 500)
    print("E2 all-pairs ...")
    e2, grid = exp_all_pairs(g, [50, 100] if q else [50, 100, 200, 300],
                             [20, 40] if q else [20, 40, 60, 80, 100, 140])
    print("E3 optimality gap ...")
    sizes = [6, 8] if q else [6, 7, 8, 9, 10, 11, 12, 13]
    e3, worst, _ = exp_gap(g, sizes, 5 if q else 40)
    print("E4 runtime ...")
    e4x, e4h = exp_runtime(g, [6, 8] if q else [6, 7, 8, 9, 10, 11, 12, 13, 14, 15],
                           {6, 8} if q else {6, 7, 8, 9, 10},
                           [10, 20] if q else [10, 20, 40, 80, 120, 160])
    print("E5 one-way streets ...")
    e5 = exp_one_way(g, 10, 5 if q else 40)
    plot_demo_route(g)

    md = [f"# Benchmark results\n\nMachine: {platform.processor() or platform.machine()}, "
          f"Python {platform.python_version()}, {platform.system()}. Graph: {g.num_nodes} nodes, "
          f"{g.num_edges} directed edges.\n"]
    md.append("## E1. Point-to-point shortest paths\n")
    md.append(md_table(["", "Dijkstra (early exit)", "A*"], [
        ["mean nodes settled", f"{e1['dij_settled']:.0f}", f"{e1['astar_settled']:.0f}"],
        ["mean time (ms)", f"{e1['dij_ms']:.3f}", f"{e1['astar_ms']:.3f}"]]))
    md.append(f"\n{e1['pairs']} random pairs; both always returned the same distance. Full single-source run: "
              f"Dijkstra {e1['full_dijkstra_ms']:.2f} ms, Bellman-Ford {e1['bellman_ford_ms']:.2f} ms.\n")
    md.append("## E2. All-pairs shortest paths\n")
    md.append(md_table(["nodes", "edges", "Floyd-Warshall (s)", "V x Dijkstra (s)"], e2))
    md.append("\nDijkstra on synthetic grids:\n")
    md.append(md_table(["nodes", "edges", "ms per run"], grid))
    md.append("\n## E3. Gap above optimal (mean % / worst % / instances solved optimally)\n")
    md.append(md_table(["stops"] + [LABEL[m] for m in HEURISTICS], e3))
    md.append(f"\nWorst case for NN + 2-opt + Or-opt: {worst[0]:.2f}% at {worst[1]} stops (seed {worst[2]}).\n")
    md.append("## E4. Running time\n")
    md.append(md_table(["stops", "Held-Karp (s)", "Brute force (s)"],
                       [(k, a, "-" if b is None else b) for k, a, b in e4x]))
    md.append("\n")
    md.append(md_table(["stops", "matrix (s)"] + [f"{LABEL[m]} (s)" for m in HEURISTICS] +
                       [f"{LABEL[m]} % above best" for m in HEURISTICS], e4h))
    md.append("\n## E5. 2-opt on one-way streets vs a symmetric version of the same stops (10 stops)\n")
    md.append(md_table(["matrix", "mean gap %", "worst gap %", "optimal"],
                       [["real (one-way streets)", f"{e5['asym'][0]:.2f}", f"{e5['asym'][1]:.1f}", e5["asym"][2]],
                        ["symmetrized", f"{e5['sym'][0]:.2f}", f"{e5['sym'][1]:.1f}", e5["sym"][2]]]))
    (OUT / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print((OUT / "summary.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
