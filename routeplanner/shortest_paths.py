"""Shortest-path algorithms on a RoadGraph.

  dijkstra       O((V + E) log V) with a binary heap. Our main workhorse.
  astar          Dijkstra guided by a straight-line-distance estimate.
                 Same answer, usually far fewer nodes settled.
  bellman_ford   O(V * E). Slower, but also works with negative weights.
                 We use it as an independent check of Dijkstra in the tests.
  floyd_warshall O(V^3) all-pairs. Only practical on small graphs; we use it
                 to show why repeated Dijkstra is the better choice here.

Every function returns distances in meters. INF means "unreachable".
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass

from .graph import RoadGraph

INF = float("inf")


@dataclass
class SearchStats:
    """Counters so we can compare algorithms by work done, not just time."""
    settled: int = 0      # nodes popped from the heap with their final distance
    relaxed: int = 0      # edges looked at


def dijkstra(g: RoadGraph, source: int, targets: set[int] | None = None,
             stats: SearchStats | None = None):
    """Single-source shortest paths from `source`.

    If `targets` is given, the search stops as soon as every target has been
    settled (popped from the heap). That is safe because, with non-negative
    weights, a node's distance never changes after it is popped.

    Returns (dist, parent) as lists indexed by node id. parent[v] is the
    previous node on the shortest path to v (-1 for the source / unreached).
    """
    n = g.num_nodes
    dist = [INF] * n
    parent = [-1] * n
    done = [False] * n
    dist[source] = 0.0
    heap = [(0.0, source)]
    remaining = set(targets) if targets is not None else None
    if remaining is not None:
        remaining.discard(source)  # the source is settled at distance 0

    while heap:
        d, u = heapq.heappop(heap)
        if done[u]:
            continue            # stale heap entry (we use "lazy deletion")
        done[u] = True
        if stats:
            stats.settled += 1
        if remaining is not None:
            remaining.discard(u)
            if not remaining:
                break
        for v, w in g.adj[u]:
            if stats:
                stats.relaxed += 1
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                parent[v] = u
                heapq.heappush(heap, (nd, v))
    return dist, parent


def astar(g: RoadGraph, source: int, target: int, stats: SearchStats | None = None):
    """Point-to-point shortest path with A*.

    Priority = distance so far + straight-line distance to the target.
    Because every road segment is at least as long as the straight line
    between its endpoints, the estimate never overestimates (admissible) and
    obeys the triangle inequality (consistent), so A* returns the exact
    shortest path, just like Dijkstra.

    Returns (distance, parent list).
    """
    n = g.num_nodes
    dist = [INF] * n
    parent = [-1] * n
    done = [False] * n
    dist[source] = 0.0
    heap = [(g.straight_line_m(source, target), source)]
    while heap:
        _, u = heapq.heappop(heap)
        if done[u]:
            continue
        done[u] = True
        if stats:
            stats.settled += 1
        if u == target:
            break
        for v, w in g.adj[u]:
            if stats:
                stats.relaxed += 1
            nd = dist[u] + w
            if nd < dist[v]:
                dist[v] = nd
                parent[v] = u
                heapq.heappush(heap, (nd + g.straight_line_m(v, target), v))
    return dist[target], parent


def bellman_ford(g: RoadGraph, source: int):
    """Relax every edge up to V-1 times. Stops early once a full round
    changes nothing. Raises ValueError if a negative cycle is reachable."""
    n = g.num_nodes
    dist = [INF] * n
    parent = [-1] * n
    dist[source] = 0.0
    for _ in range(n - 1):
        changed = False
        for u in range(n):
            if dist[u] == INF:
                continue
            for v, w in g.adj[u]:
                if dist[u] + w < dist[v]:
                    dist[v] = dist[u] + w
                    parent[v] = u
                    changed = True
        if not changed:
            break
    else:
        # we used all V-1 rounds; one more improving edge means a negative cycle
        for u in range(n):
            for v, w in g.adj[u]:
                if dist[u] + w < dist[v]:
                    raise ValueError("negative cycle")
    return dist, parent


def floyd_warshall(g: RoadGraph) -> list[list[float]]:
    """All-pairs shortest distances. dist[i][j] after considering
    intermediate nodes 0..k is built up one k at a time."""
    n = g.num_nodes
    dist = [[INF] * n for _ in range(n)]
    for u in range(n):
        dist[u][u] = 0.0
        for v, w in g.adj[u]:
            if w < dist[u][v]:
                dist[u][v] = w
    for k in range(n):
        dk = dist[k]
        for i in range(n):
            dik = dist[i][k]
            if dik == INF:
                continue
            di = dist[i]
            for j in range(n):
                cand = dik + dk[j]
                if cand < di[j]:
                    di[j] = cand
    return dist


def reconstruct_path(parent: list[int], source: int, target: int) -> list[int]:
    """Walk parent pointers back from target. Returns [] if unreachable."""
    if source == target:
        return [source]
    if parent[target] == -1:
        return []
    path = [target]
    while path[-1] != source:
        path.append(parent[path[-1]])
    path.reverse()
    return path


def distance_matrix(g: RoadGraph, stops: list[int]):
    """Road distance between every ordered pair of stops.

    Runs one Dijkstra per stop (k runs), each stopping early once all other
    stops are settled. Cost: O(k (V + E) log V), versus O(V^3) for
    Floyd-Warshall on the whole map.

    Returns (matrix, legs) where matrix[i][j] is the distance from stop i to
    stop j and legs[i][j] is the node path for that leg (for drawing maps).
    """
    k = len(stops)
    matrix = [[0.0] * k for _ in range(k)]
    legs = [[[] for _ in range(k)] for _ in range(k)]
    stop_set = set(stops)
    for i, s in enumerate(stops):
        dist, parent = dijkstra(g, s, targets=stop_set)
        for j, t in enumerate(stops):
            if dist[t] == INF:
                raise ValueError(f"stop {t} is not reachable from stop {s}")
            matrix[i][j] = dist[t]
            legs[i][j] = reconstruct_path(parent, s, t)
    return matrix, legs
