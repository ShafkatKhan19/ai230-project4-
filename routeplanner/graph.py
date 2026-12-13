"""Road graph data structure and helpers.

The road network is a weighted, directed graph:
  * a node is a road intersection (or a point along a road) with a latitude
    and longitude,
  * an edge u -> v is a drivable road segment, weighted by its length in
    meters. A one-way street only gets the edge in its legal direction.

Nodes are stored with compact integer ids 0..n-1 so we can use plain Python
lists instead of dictionaries in the hot loops of the algorithms.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

EARTH_RADIUS_M = 6_371_000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two points, in meters."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


class RoadGraph:
    """Directed weighted graph stored as an adjacency list."""

    def __init__(self) -> None:
        self.lat: list[float] = []
        self.lon: list[float] = []
        self.osm_id: list[int] = []          # original OpenStreetMap id of each node
        self.adj: list[list[tuple[int, float]]] = []   # adj[u] = [(v, weight), ...]

    # ----- building -------------------------------------------------------
    def add_node(self, lat: float, lon: float, osm_id: int = -1) -> int:
        """Add a node and return its integer id."""
        self.lat.append(lat)
        self.lon.append(lon)
        self.osm_id.append(osm_id)
        self.adj.append([])
        return len(self.adj) - 1

    def add_edge(self, u: int, v: int, weight: float) -> None:
        """Add a directed edge u -> v. Weights must be non-negative."""
        if weight < 0:
            raise ValueError("road lengths cannot be negative")
        self.adj[u].append((v, weight))

    # ----- queries --------------------------------------------------------
    @property
    def num_nodes(self) -> int:
        return len(self.adj)

    @property
    def num_edges(self) -> int:
        return sum(len(edges) for edges in self.adj)

    def neighbors(self, u: int) -> list[tuple[int, float]]:
        return self.adj[u]

    def straight_line_m(self, u: int, v: int) -> float:
        """As-the-crow-flies distance between two nodes (used by A*)."""
        return haversine_m(self.lat[u], self.lon[u], self.lat[v], self.lon[v])

    def reversed(self) -> "RoadGraph":
        """Return a copy with every edge flipped (needed for SCC)."""
        rev = RoadGraph()
        rev.lat, rev.lon, rev.osm_id = list(self.lat), list(self.lon), list(self.osm_id)
        rev.adj = [[] for _ in range(self.num_nodes)]
        for u in range(self.num_nodes):
            for v, w in self.adj[u]:
                rev.adj[v].append((u, w))
        return rev

    def induced_subgraph(self, keep: set[int]) -> "RoadGraph":
        """Return the subgraph on the nodes in `keep`, with ids renumbered."""
        new_id = {}
        sub = RoadGraph()
        for u in sorted(keep):
            new_id[u] = sub.add_node(self.lat[u], self.lon[u], self.osm_id[u])
        for u in sorted(keep):
            for v, w in self.adj[u]:
                if v in new_id:
                    sub.add_edge(new_id[u], new_id[v], w)
        return sub

    def nearest_node(self, lat: float, lon: float) -> int:
        """Linear scan for the node closest to a coordinate (fine for ~10^4 nodes)."""
        return min(range(self.num_nodes),
                   key=lambda u: haversine_m(lat, lon, self.lat[u], self.lon[u]))

    # ----- file I/O -------------------------------------------------------
    def save_csv(self, nodes_path: Path, edges_path: Path) -> None:
        with open(nodes_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "osm_id", "lat", "lon"])
            for u in range(self.num_nodes):
                w.writerow([u, self.osm_id[u], f"{self.lat[u]:.7f}", f"{self.lon[u]:.7f}"])
        with open(edges_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["u", "v", "length_m"])
            for u in range(self.num_nodes):
                for v, length in self.adj[u]:
                    w.writerow([u, v, f"{length:.2f}"])

    @classmethod
    def load_csv(cls, nodes_path: Path, edges_path: Path) -> "RoadGraph":
        g = cls()
        with open(nodes_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                # ids in the file are already 0..n-1 in order
                g.add_node(float(row["lat"]), float(row["lon"]), int(row["osm_id"]))
        with open(edges_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                g.add_edge(int(row["u"]), int(row["v"]), float(row["length_m"]))
        return g


def strongly_connected_components(g: RoadGraph) -> list[list[int]]:
    """Kosaraju's algorithm, written iteratively so deep graphs don't hit
    Python's recursion limit. Runs in O(V + E).

    Pass 1: DFS on g, record nodes in order of finishing time.
    Pass 2: DFS on the reversed graph in decreasing finish order; each tree
            found is one strongly connected component.
    """
    n = g.num_nodes
    visited = [False] * n
    finish_order: list[int] = []
    for start in range(n):
        if visited[start]:
            continue
        visited[start] = True
        stack = [(start, 0)]          # (node, index of next neighbor to look at)
        while stack:
            u, i = stack[-1]
            if i < len(g.adj[u]):
                stack[-1] = (u, i + 1)
                v = g.adj[u][i][0]
                if not visited[v]:
                    visited[v] = True
                    stack.append((v, 0))
            else:
                stack.pop()
                finish_order.append(u)

    rev = g.reversed()
    comp = [-1] * n
    components: list[list[int]] = []
    for start in reversed(finish_order):
        if comp[start] != -1:
            continue
        cid = len(components)
        members = [start]
        comp[start] = cid
        stack = [start]
        while stack:
            u = stack.pop()
            for v, _ in rev.adj[u]:
                if comp[v] == -1:
                    comp[v] = cid
                    members.append(v)
                    stack.append(v)
        components.append(members)
    return components


def largest_scc(g: RoadGraph) -> RoadGraph:
    """Keep only the biggest strongly connected component, so that every
    node can reach every other node (otherwise some delivery stops would be
    impossible to visit and return from)."""
    biggest = max(strongly_connected_components(g), key=len)
    return g.induced_subgraph(set(biggest))
