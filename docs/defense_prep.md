---
title: "Project 4 defense prep"
subtitle: "Read this before Monday. Not part of the submission."
---

# 1. The project in 30 seconds

"A courier leaves a depot, visits k addresses and comes back. On a real
street map that splits into two problems. Road distance between two stops is
a shortest-path problem, which Dijkstra solves exactly and fast. The order of
the stops is the Traveling Salesman Problem, which is NP-hard. I solve it
exactly with Held-Karp dynamic programming up to about 15 stops, and with
heuristics beyond that, and I measured how far the heuristics are from
optimal. The surprise was that the textbook heuristic, 2-opt, does badly
here because of one-way streets, and I showed that directly."

# 2. What he grades, and what to say out loud

His Project 4 page grades five pass/fail boxes, 20 points each. Two of them
are about what you say: name three menu pieces out loud, and answer three
questions. Keep the whole presentation under 10 minutes, with the project
running on your shared screen.

## The three menu pieces (say these words)

1. **Dijkstra.** The graph piece, and it's my own code
   (`shortest_paths.py`, the `dijkstra` function).
2. **Heap.** The priority queue inside Dijkstra, Python's `heapq`.
3. **Dynamic programming.** Held-Karp, which finds the exact best order
   (`tsp.py`, `held_karp`).

Extras if he asks: nearest neighbor is a **greedy** algorithm, and the map
cleanup finds **strongly connected components** with two DFS passes
(Kosaraju), then renumbers the kept nodes with a **hash table** (a `dict`
from old node numbers to new ones, in `induced_subgraph`). A*, Bellman-Ford, Floyd-Warshall, 2-opt, Or-opt and
annealing are extra algorithms I compare against.

## Question 1: which algorithm does the heavy lifting, and why that one?

"Dijkstra. It's the only part that touches the real map: every distance in
the table and every road on the drawn route comes from it. I run it once
from each stop and stop early once all the other stops are reached. I chose
it because road lengths are never negative, the map is sparse, and with a
heap it runs in O((V + E) log V), about 0.44 ms on this map. Floyd-Warshall
would give all pairs but takes 3.4 s here, and A* only helps for one target
at a time. After that, Held-Karp does the ordering, but it only ever sees a
small table of numbers between stops."

## Question 2: what happens if the data becomes ten times bigger?

* **Ten times the map** (about 13,000 road points): Dijkstra grows a little
  faster than linear. On a street grid with 12,996 nodes one run took about
  11 ms, against 0.64 ms on a grid of 1,296 nodes (measured on Dec 13 on
  the cloud machine). So a 13-stop table goes from about 7 ms to about
  0.15 s. Still instant. Floyd-Warshall would be about 1,000 times slower,
  which is why I don't use it.
* **Ten times the stops** (12 deliveries to 120): Held-Karp is O(k² 2^k), so
  it's out. It already takes 142 ms at 15 stops and would need hundreds of
  millions of table entries at 25. The planner switches to the heuristics,
  which still finish in 0.19 s at 160 stops, with the table taking 0.18 s.
  The catch is that nothing proves those routes are the best.

## Question 3: what input would break it?

* **Negative road lengths.** Dijkstra would give wrong answers, so
  `add_edge` refuses them.
* **A stop you can reach but can't leave** (a one-way dead end). Then no
  round trip exists. I prevent this by keeping only the largest strongly
  connected component when I build the map; it removed 154 of 1,442 nodes.
* **Too many stops for the exact method.** Held-Karp refuses more than 15
  deliveries, because time and memory double with every stop.
* **Stops on both sides of the depot** make the greedy guess bad: a test
  with stops at 1, −2, 4, −8 and 16 on a line gives 62 for greedy and 48 for
  the best route. That's why I improve it with 2-opt and Or-opt.
* **An address outside the map** gets snapped to the nearest road point,
  which may be far away, so that route would be wrong for that address.

## Dijkstra, line by line (he grades this box)

`routeplanner/shortest_paths.py`, lines 42 to 71:

* `dist = [INF] * n`, `parent = [-1] * n`, `done = [False] * n`: one slot
  per road point. Lists, not dictionaries, because nodes are numbered 0 to
  n − 1.
* `dist[source] = 0.0` and `heap = [(0.0, source)]`: start at the source.
* `remaining = set(targets)`: the stops still to reach, so it can stop
  early. The source is removed because it's already at distance 0.
* `while heap:` then `d, u = heapq.heappop(heap)`: take the closest point
  not finished yet.
* `if done[u]: continue`: an old, longer entry for a point already
  finished. I skip it instead of updating the heap ("lazy deletion").
* `done[u] = True`: its distance is now final, because every other path to
  it would go through a point that's at least as far.
* `remaining.discard(u)` and `if not remaining: break`: once every stop is
  finished, stop.
* `for v, w in g.adj[u]:` then `nd = d + w`: try driving from u to each
  neighbor v.
* `if nd < dist[v]:` update `dist[v]` and `parent[v]`, and push
  `(nd, v)` on the heap.
* `return dist, parent`: following `parent` back from a stop gives the
  actual roads.

# 3. 2-minute demo script

Before class, open a Command Prompt in the project folder, activate the venv
(`.venv\Scripts\activate`), run `git pull`, and start the demo once to check
it opens. On a Mac `python3` may be needed instead of `python`.

## Live demo in the browser (use this one)

```
python -m routeplanner demo
```

The browser opens the map by itself at http://127.0.0.1:8000. If it
doesn't, type that address in. If port 8000 is busy, the terminal prints
the address it used instead. Keep the terminal window open while you
present: closing it stops the page. Press Ctrl+C in it when you're done.

The sidebar has three numbered steps (choose the stops, plan the route,
compare the routes), so you can point at each one as you go.

**Step 1. The sample stops (40 s).** Press **Sample stops**; the map zooms
to the stops. Then press **Plan route**. The orange quick guess drives along
the roads first, then the green improved route draws over it, and the green
badges show the order the van visits the stops. The panel on the right shows
"19% shorter" with both distances as bars. Expected: "Improved route is 19%
shorter: 3.3 km vs 4.0 km" and "Checked exactly with Held-Karp: no shorter
order exists." Say: "The depot is Central Station and the stops are seven
landmarks, each snapped to the nearest road. The quick guess always drives
to the closest stop next. Fixing the order saves 19%, and Held-Karp proves
there's no shorter order."

**Step 2. Your own stops (30 s).** Click a few places on the map to add
stops (click a stop to remove it), then **Plan route** again. Say: "Any
stops work. The route always follows real roads and one-way streets."

**Step 3. A bigger job (40 s).** Set the number next to Random to 20,
press **Random**, then **Plan route**. Say: "With 20 stops there are
about 2.4 quintillion orders, so the demo no longer checks them all. It uses
the best heuristic instead." Open "All methods on these stops" to show
nearest neighbor, 2-opt, Or-opt and annealing side by side. The stops are
random, so the numbers change every time. To show the layers, untick
"Quick guess" in the "Map layers and legend" box so only the green route is
left, and untick "Road network" to see the route on its own. Press F to show
the whole map again.

**Step 4. Tests (10 s, optional).** In a second Command Prompt (the first
one is running the demo): `python -m pytest -q`. 123 tests pass in a couple
of seconds.

## Backup: the same demo in the terminal

Use this if the browser page won't open. Run each command once the night
before so nothing is slow the first time.

**Step 1. The map (10 s).**

```
python -m routeplanner info
```

Say: "Real OpenStreetMap data for central Helsinki: 1,288 road points, 1,949
directed road segments, 749 of them one-way. I kept only the largest
strongly connected component, so every stop can be reached and left."

**Step 2. Shortest paths (20 s).**

```
python -m routeplanner path --seed 1
```

Expected: both say 1708.3 m; Dijkstra settles 1,116 nodes, A* settles 351.
Say: "Same answer, A* does a third of the work because it aims at the
target. It's exact because the straight-line distance never overestimates."

**Step 3. Your own addresses (30 s).**

```
python -m routeplanner plan --stops-file data/sample_stops.csv --map demo.png
```

Expected: nearest neighbor 22.88% above optimal, 2-opt 2.82%, Or-opt,
annealing and Held-Karp all at 0.00%. Open `demo.png` to show the route.
Say: "The CSV is just names and coordinates. Each one snaps to the nearest
road. Greedy is 23% too long; local search fixes it."

**Step 4. The interesting case (30 s).**

```
python -m routeplanner plan --deliveries 12 --seed 5
```

Expected: nearest neighbor and 2-opt both 10.07%, Or-opt 2.41%, annealing
and Held-Karp 0.00%. Say: "Here 2-opt can't improve the greedy tour at all.
Every reversal would drive a one-way street the wrong way, so each one looks
worse. Or-opt moves stops without reversing and gets within 2.4%; annealing
finds the optimum."

**Step 5. Scale and tests (30 s).**

```
python -m routeplanner plan --deliveries 40 --seed 2
python -m pytest -q
```

Expected: no Held-Karp column at 40 stops (too big); Or-opt and annealing
both 11,250.8 m versus 13,798.6 m for greedy. 123 tests pass in a couple
of seconds. Say: "At 40 stops exact is out of reach, so I can only compare the
heuristics with each other. The tests check Dijkstra against Bellman-Ford
and Floyd-Warshall, and Held-Karp against brute force."

# 4. Walk through the code

Know these well enough to explain line by line. The rest is plumbing.

## graph.py

* `RoadGraph`: four parallel lists. `adj[u]` is a list of `(v, length)`.
  Nodes are 0..n-1 so the algorithms can use lists, not dictionaries.
* `add_edge` refuses negative lengths, because Dijkstra would be wrong with
  them.
* `strongly_connected_components` is Kosaraju. Pass 1: DFS, record each
  node when it finishes. Pass 2: DFS on the reversed graph, starting from
  the latest-finishing node; each tree is one SCC. It's written with an
  explicit stack, `(node, next neighbor index)`, because recursion would
  hit Python's limit. O(V + E).

## shortest_paths.py

* `dijkstra`: `dist`, `parent`, `done` lists. Heap of `(distance, node)`.
  Pop; if `done[u]` it's a stale entry, skip it (lazy deletion instead of
  decrease-key). Mark done, then relax each edge: if `d + w < dist[v]`,
  update and push. The `targets` set lets it stop once every stop is done.
  Safe because with non-negative weights a popped node's distance is final.
* `astar`: same loop, but the heap key is `dist[v] + straight_line(v, t)`,
  and it stops when the target is popped.
* `bellman_ford`: up to V − 1 rounds relaxing every edge; stops early when a
  round changes nothing; if all rounds were used, one more check finds a
  negative cycle.
* `floyd_warshall`: `dist[i][j]` starts as direct edges; for each `k`,
  `dist[i][j] = min(dist[i][j], dist[i][k] + dist[k][j])`.
* `distance_matrix`: one early-exit Dijkstra per stop, and it stores each
  leg's path so the full route can be drawn.

## tsp.py (the part he'll ask most about)

* A tour is a list starting with 0 (the depot), for example `[0, 3, 1, 2]`.
  `tour_cost` adds every leg plus the leg back to the depot.
* `held_karp`: stops 1..k-1 are bits 0..m-1 of an integer `S`.
  `best[S][j]` = shortest path from the depot through exactly the stops in
  `S`, ending at stop `j + 1`. Base: `best[1 << j][j] = D[0][j+1]`. The loop
  goes through `S` in increasing order, and for each reachable `(S, j)` tries
  every stop `t` not in `S`: `S2 = S | (1 << t)`. Because `S2 > S`, it is
  always processed later, so every entry is final before it's used.
  `came_from` remembers the previous stop, and the last loop walks it
  backwards to rebuild the order.
* `nearest_neighbor`: from the current stop pick the closest unvisited one.
* `_prefix_costs`: `fwd[p]` is the cost of driving the tour from position 0
  to p forwards; `bwd[p]` is the cost of the same stops driven backwards.
* `reversal_delta` (2-opt): reversing `tour[i..j]` replaces
  `a → t_i ... t_j → c` with `a → t_j ... t_i → c`. Old cost:
  `D[a][t_i] + (fwd[j] − fwd[i]) + D[t_j][c]`. New cost:
  `D[a][t_j] + (bwd[j] − bwd[i]) + D[t_i][c]`. Both in O(1). On a symmetric
  matrix the middle terms are equal and cancel, which is the usual 2-opt
  formula with 4 edges.
* `relocation_delta` (Or-opt): cut `tour[i..j]` from between `a` and `c`,
  paste it between `x` and `y`. Change = `(D[x][t_i] + D[t_j][y] − D[x][y])
  − (D[a][t_i] + D[t_j][c] − D[a][c])`. The segment keeps its direction, so
  its inside cost doesn't change.
* `simulated_annealing`: random move; accept if better, or if worse with
  probability `exp(−Δ / T)`; `T` shrinks by a constant factor each step from
  one average leg down to 0.1% of that. Keeps the best tour ever seen. Seeded.

## planner.py and cli.py

`plan_route` = distance matrix, then `solve_order`, then stitch legs. The CLI
just wires arguments to that and prints a table. `random_stops` always puts
the depot (nearest node to Helsinki Central Station) first.

# 5. Likely questions and short answers

**Why is Held-Karp O(n² 2ⁿ)?** There are 2^(n−1) subsets of non-depot stops
and up to n − 1 possible end stops, so about n·2ⁿ table entries. Each entry
tries up to n − 1 next stops. n·2ⁿ × n = n² 2ⁿ. Memory is the table,
O(n 2ⁿ). At 13 stops the inner loop runs about 590,000 times; brute force
would check 12! = 479 million tours.

**Why is Held-Karp correct?** Optimal substructure: in the best path through
S ending at j, the part before j must be the best path through S − {j}
ending at its last stop, or you could swap in a shorter one. That's the
same argument as every DP we did in Project 3.

**Why is the A* heuristic admissible?** h(v) is the straight-line distance
from v to the target. Every road segment is at least as long as the straight
line between its ends (I round lengths up to make this exactly true), and
by the triangle inequality a chain of straight lines is at least as long as
the one straight line from start to end. So h(v) ≤ the real road distance.
It's also consistent: h(u) ≤ w(u, v) + h(v), which is why A* can close nodes
like Dijkstra and still be exact.

**If A* does 62% less work, why is it only 25% faster?** Each A* step
computes a haversine distance (sines, cosines, a square root), which costs
far more than one addition. The operation count isn't the whole story, the
same point as Project 1.

**Why Dijkstra and not Floyd-Warshall for the matrix?** Floyd-Warshall is
O(V³) and computes all 1.6 million pairs; I need only k² pairs. k Dijkstra
runs is O(k (V + E) log V). Measured: Floyd-Warshall takes 3.4 s on the full
map, even all-pairs Dijkstra takes 0.55 s, and the 13-stop matrix takes 7 ms.

**Why does 2-opt get stuck?** It only looks at tours one reversal away. A
2-opt local optimum is a tour where every single reversal makes it longer,
but getting to the global optimum might need two or three changes at once,
each of which looks bad alone. Here it's worse because of one-way streets:
reversing a segment means driving it backwards, which often costs a detour
around every block. On symmetric versions of the same stops 2-opt's average
gap drops from 9.1% to 0.3%.

**Why not Christofides or the MST 2-approximation?** Both need a symmetric
matrix. Mine is asymmetric. Symmetrizing it would plan routes that drive the
wrong way down one-way streets.

**How do you know annealing finds the optimum?** For up to 13 stops I
checked against Held-Karp: 319 of 320 optimal, the other 0.3% off. Above 15
stops I can't check; I only know it's at least as good as the others. It
has no guarantee.

**Prove TSP is NP-hard.** Reduce Hamiltonian Cycle: same vertices,
D[i][j] = 1 if the edge exists, 2 if not. A Hamiltonian cycle exists iff
there's a tour of length ≤ n. The construction is O(n²). It works for
directed graphs and the 1/2 weights obey the triangle inequality, so it
covers asymmetric metric instances like mine. It's in NP because you can
check a tour in O(n).

**So is every one of your instances hard?** No. NP-hard is about the worst
case. Small instances are easy in practice, which is why Held-Karp handles
15 stops in 0.14 s.

**Why Helsinki and not New York?** The honest answer: the environment the
project was built in couldn't download map data (the OpenStreetMap and
DIMACS servers were blocked), and the Helsinki extract ships inside an
open-source Python library. The code doesn't depend on the city:
`tools/build_dataset.py` turns any OpenStreetMap file into the CSVs.

**Why is the map so small?** Same reason. To show scaling I also ran
Dijkstra on synthetic grids up to 19,600 nodes.

**Why distance and not travel time?** Simpler, and OpenStreetMap speed
limits are patchy. Swapping in travel time only changes the edge weight;
every algorithm stays the same. It's in the limitations.

**What happens with negative weights?** Dijkstra breaks, so `add_edge`
refuses them. Bellman-Ford would still work, and it detects negative
cycles. Road lengths can't be negative anyway.

**How did you test it?** 123 tests: Dijkstra against Bellman-Ford and
Floyd-Warshall on random graphs, A* against Dijkstra on real trips,
Held-Karp against brute force, every 2-opt and Or-opt move price against
recomputing the full tour, and that every planned route only uses real
roads in the legal direction.

**How does the live demo work?** `routeplanner/demo.py` is a small web
server from Python's standard library (no Flask), running only on your own
laptop. The page draws the roads from the same CSV files the planner uses,
so it needs no internet. When you press Plan route, the page sends the stop
numbers to the server, which runs the same planner code as the terminal:
Dijkstra from every stop for the distance matrix, nearest neighbor for the
quick guess, then 2-opt, Or-opt and annealing, plus Held-Karp up to 12
stops. It sends back both routes as lists of road points, and the page
animates them.

**What was AI-assisted?** Say exactly what the report's section 11 says,
in your own words. The code, tests, benchmarks, report and slides were
drafted with Claude. Be ready to show that you understand it, which is what
this document is for.

**What would you do next?** Travel times, delivery time windows, van
capacity, a bigger map, and a faster language for the inner loops.

# 6. Weak spots to own before he finds them

* Annealing is slower than exact Held-Karp below about 15 stops (about 70 ms vs
  28 ms at 13 stops). For small jobs you'd just use Held-Karp; heuristics matter
  for bigger ones.
* Above 15 stops there's no proof any tour is optimal.
* The worst Or-opt case is 21% above optimal. Local search can still fail
  badly on a single instance.
* Annealing's settings were tuned on 15 instances (different seeds from the
  test set). `python bench/tune_annealing.py` reproduces the tuning.
* The map is small and the sample landmark coordinates are approximate.

# 7. Numbers to remember

| | |
|---|---|
| map | 1,288 nodes, 1,949 edges, 749 one-way |
| A* vs Dijkstra | 243 vs 637 nodes settled, 0.22 vs 0.30 ms |
| Bellman-Ford vs Dijkstra | 7.2 ms vs 0.44 ms, about 16× slower |
| all pairs, full map | Floyd-Warshall 3.4 s, V × Dijkstra 0.55 s |
| Held-Karp | 13 stops 26 ms, 15 stops 0.14 s |
| brute force | 10 stops 0.21 s |
| mean gap, 6 to 13 stops | greedy 15 to 19%, 2-opt 5 to 10% (11 stops: 10.4%), Or-opt under 3%, annealing about 0% |
| annealing | optimal 319 of 320, about 70 ms |
| one-way effect | 2-opt 9.1% real vs 0.3% symmetric |
| tests | 123 |
