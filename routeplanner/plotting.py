"""Draw the road network and a planned route (optional; needs matplotlib)."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")            # write files, no window needed
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402


def plot_route(g, plan, out_path, title=""):
    fig, ax = plt.subplots(figsize=(7, 8))
    # road network in light grey
    for u in range(g.num_nodes):
        for v, _ in g.adj[u]:
            ax.plot([g.lon[u], g.lon[v]], [g.lat[u], g.lat[v]], color="#d0d0d0", lw=0.6, zorder=1)
    # the route
    xs = [g.lon[u] for u in plan.path]
    ys = [g.lat[u] for u in plan.path]
    ax.plot(xs, ys, color="#1f77b4", lw=2.2, zorder=2)
    # stops, numbered in visiting order
    for rank, idx in enumerate(plan.order):
        node = plan.stops[idx]
        if rank == 0:
            ax.scatter(g.lon[node], g.lat[node], s=160, marker="s", color="#d62728", zorder=4)
            ax.annotate("Depot", (g.lon[node], g.lat[node]), xytext=(6, 6),
                        textcoords="offset points", fontsize=9, weight="bold")
        else:
            ax.scatter(g.lon[node], g.lat[node], s=70, color="#ff7f0e", edgecolor="black", zorder=3)
            ax.annotate(str(rank), (g.lon[node], g.lat[node]), xytext=(4, 4),
                        textcoords="offset points", fontsize=8)
    ax.set_title(title)
    ax.xaxis.set_major_locator(MaxNLocator(5))
    ax.set_xlabel("longitude")
    ax.set_ylabel("latitude")
    ax.set_aspect(1 / 0.5)   # at 60 degrees north, one degree of longitude is about half a degree of latitude
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
