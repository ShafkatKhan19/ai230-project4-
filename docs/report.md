---
title: "Project 4 Capstone: A Delivery Route Planner on a Real Road Network"
subtitle: "AI 230 Introduction to Algorithms, Fall 2026, Prof. Yair Chaya"
author: "Shafkat Khalek Khan"
date: "December 2026"
---

Code: <https://github.com/ShafkatKhan19/ai230-project4->

Every number in this report comes from `python bench/run_benchmarks.py`
(saved in `results/`) or from the test suite. Random choices are seeded, so
the gaps and node counts come out the same on every run.

# 1. Problem

A courier leaves a depot, drops off parcels at a list of addresses, and comes
back. Two questions have to be answered:

* **How far is it from one stop to another by road?** This is a
  shortest-path problem. It is easy: Dijkstra solves it exactly.
* **In what order should the stops be visited?** This is the Traveling
  Salesman Problem (TSP). It is NP-hard, so for many stops there is no fast
  exact method and I use heuristics.

The syllabus asks for a graph-algorithm application with at least one hard
subproblem handled by a heuristic. This project fits that: shortest paths
(Week 13) feed into an NP-hard problem solved with heuristics (Weeks 14
and 15).

**Input:** a road map and a list of stops, the first one being the depot.
**Output:** the order of the stops, the full path on the roads, and its
length in meters. The route must use real roads in their legal direction,
visit every stop, and end at the depot.

# 2. What the system does

It plans delivery routes on the real street map of central Helsinki from
OpenStreetMap. There are two ways to use it.

**Command line** (`python -m routeplanner ...`): plan a route for random or
given stops, find one shortest path, print map stats, or save a picture of
the route.

**Browser demo** (`python -m routeplanner demo`): a local web page with three
steps.

1. **Choose the stops.** Click the map, load the sample stops, or pick a
   random set of 5 to 30 deliveries.
2. **Plan the route.** The server builds the distance table and orders the
   stops.
3. **Compare the routes.** The map shows the quick greedy route and the
   improved route on top of each other, with the visit order numbered. A
   panel shows how much shorter the improved route is and how every method
   did on those stops.

Map layers (roads, stops, labels, each route, visit numbers) can be switched
on and off, and the map zooms and pans. The page draws the map itself, so it
needs no internet connection.

On the sample stops (7 deliveries plus the depot), the greedy route is
4.0 km and the improved route is 3.3 km: **19% shorter, 753 m saved.** That
route is the exact optimum from Held-Karp. The 8 Dijkstra runs behind it take
about 5 ms.

# 3. Architecture

The planner is a pipeline of four steps (`routeplanner/planner.py`):

| Step | What it does | Algorithm |
|---|---|---|
| 1. Snap | Each stop becomes its nearest road node | linear scan |
| 2. Distances | Road distance between every pair of stops | Dijkstra from each stop, stopping once all stops are reached |
| 3. Order | Pick the visiting order | Held-Karp (exact) or heuristics |
| 4. Stitch | Join the saved paths into one route | list join |

Only step 2 touches the big map, and it is polynomial. Step 3 is the hard
part, but it only sees a small k × k table of distances. So the size of the
map and the number of stops are separate problems.

**Data.** `tools/build_dataset.py` reads the Helsinki extract that ships with
the pyrosm library once and saves it as two CSV files in `data/`. After that
the planner needs only the Python standard library.

| Map fact | Value |
|---|---|
| Road points (nodes) | 1,288 |
| Directed road segments (edges) | 1,949 |
| One-way segments | 749 |
| Map size | about 1.0 km × 1.7 km |
| Nodes removed (outside the largest strongly connected component) | 154 of 1,442 |

The script keeps only roads a van can use, adds one direction for one-way
streets and both directions for the rest, and weights each segment by its
length in meters. It then keeps the largest strongly connected component
(Kosaraju's algorithm), so every stop can be reached and left.

**Code map**

| File | Role |
|---|---|
| `routeplanner/graph.py` | road graph (adjacency list), map loading, SCC filter |
| `routeplanner/shortest_paths.py` | Dijkstra, A*, Bellman-Ford, Floyd-Warshall |
| `routeplanner/tsp.py` | Held-Karp, brute force, nearest neighbor, 2-opt, Or-opt, annealing |
| `routeplanner/planner.py` | the four-step pipeline |
| `routeplanner/cli.py` | command line |
| `routeplanner/demo.py`, `demo_page.html` | local web server and browser page |
| `bench/run_benchmarks.py` | every experiment in Section 7 |
| `bench/tune_annealing.py` | the tuning run for annealing |
| `tests/` | 123 tests |

# 4. Shortest paths

| Algorithm | Time | Used for |
|---|---|---|
| Dijkstra (binary heap, lazy deletion) | O((V + E) log V) | the distance table; stops early once all targets are reached |
| A* (straight-line estimate) | same worst case, explores less | single trips, compared with Dijkstra |
| Bellman-Ford | O(VE) | independent check on Dijkstra in the tests |
| Floyd-Warshall | O(V³) | all pairs, compared with V runs of Dijkstra |

* **Why Dijkstra is correct:** all weights are non-negative, so once a node
  is taken off the heap its distance can't get shorter. That is also why it
  is safe to stop as soon as every target stop has been taken off.
* **Why A* gives the same answer:** a road segment is never shorter than
  the straight line between its ends, so the straight-line estimate never
  overestimates and is consistent. To make sure of this, segment lengths are
  rounded up to the centimeter, never down.

# 5. The hard part: ordering the stops

**Why it is NP-hard.** Directed Hamiltonian Cycle reduces to it. Given a
directed graph H with n vertices, set D[i][j] = 1 if H has the edge i → j and
2 otherwise. H has a Hamiltonian cycle exactly when there is a tour of length
n, since such a tour can only use weight-1 edges. The weights 1 and 2 also
satisfy the triangle inequality, like real road distances do, and
Hamiltonian Cycle stays NP-complete even on planar directed graphs (Plesník,
1979). NP-hard is about the worst case: small Helsinki instances are still
easy to solve exactly.

**Exact methods** (used as ground truth up to 15 stops):

* **Brute force** tries all (k − 1)! orders.
* **Held-Karp** is dynamic programming over subsets. best[S][j] is the
  shortest path from the depot through exactly the stops in S, ending at j:
  best[S][j] = min over i in S − {j} of best[S − {j}][i] + D[i][j]. Time
  O(k² 2^k), memory O(k 2^k). At 13 stops that is about 590,000 inner steps
  instead of 479 million tours.

**Heuristics** (no guarantee, measured against Held-Karp):

| Method | Idea | Cost per pass |
|---|---|---|
| Nearest neighbor | always drive to the closest stop not yet visited | O(k²) |
| 2-opt | reverse a piece of the tour if that makes it shorter | O(k²) moves, each priced in O(1) with prefix sums |
| Or-opt | move a run of 1 to 3 stops elsewhere, same direction | O(k²) moves |
| Simulated annealing | random 2-opt and Or-opt moves; sometimes accepts a worse tour early on to escape a local optimum | 60,000 steps |

The annealing temperature starts at about one average leg and drops to 0.1%
of that. I picked it with `bench/tune_annealing.py` on 15 separate instances
of 12 deliveries: starting at 5% of a leg gave a 2.7% average gap, 30% gave
1.3%, and 100% gave 0.0%. These instances use different seeds from the
results below.

# 6. Design decisions

| Decision | Alternative | Why |
|---|---|---|
| Adjacency list | Adjacency matrix | The map is sparse (E ≈ 1.5 V), so a matrix would waste almost all of its V² cells |
| Dijkstra from each stop, stopping early | Floyd-Warshall, or A* for every pair | Only the k × k table between stops is needed, and one Dijkstra run gives a whole row at once |
| Round segment lengths up | Round to nearest | Rounding down could make a segment shorter than the straight line, which breaks the A* guarantee |
| Keep only the largest SCC | Keep the whole map | Otherwise some stops can be reached but not left, and no tour exists |
| Held-Karp for exact answers | Brute force | 2.0 ms vs 211 ms at 10 stops, and it still works at 15 |
| Add Or-opt and annealing | Plain 2-opt | On one-way streets 2-opt reverses pieces of the route and gets stuck (Section 7) |
| Measured heuristics | Christofides (1.5× guarantee) | Christofides needs a symmetric table; mine is not, because of one-way streets |
| Standard-library server, map drawn in the browser | Flask with online map tiles | Nothing to install, and the demo works offline in class |

# 7. Results

Machine: cloud VM, Intel Xeon 2.3 GHz, Python 3.13. Times vary by machine
and by about 10% between runs.

**Shortest paths (500 random trips)**

| | Dijkstra (early exit) | A* |
|---|---|---|
| Nodes settled, mean | 637 | 243 |
| Time per trip, mean | 0.30 ms | 0.22 ms |

Both gave the same distance on all 500 trips. A* looks at 62% fewer nodes but
is only about 25% faster, because each A* step computes a haversine distance,
which is much more expensive than an addition. A full single-source Dijkstra
takes 0.44 ms and Bellman-Ford takes 7.2 ms.

**All pairs and scaling**

| | Floyd-Warshall | V × Dijkstra |
|---|---|---|
| 216 nodes | 0.033 s | 0.016 s |
| 1,288 nodes (full map) | 3.4 s | 0.55 s |

The table between stops takes 7 ms for 13 stops and 0.18 s for 160. On
synthetic grids one Dijkstra run went from 0.9 ms (1,600 nodes) to 17.8 ms
(19,600 nodes), a bit more than linear, as O((V + E) log V) predicts.

![All-pairs comparison and Dijkstra scaling](../results/e2_all_pairs_and_scaling.png){width=85%}

**How close the heuristics get to optimal** (40 random instances at each of 8
sizes from 6 to 13 stops, 320 in total, each solved exactly with Held-Karp)

| Method | Mean gap | Worst gap | Optimal |
|---|---|---|---|
| Nearest neighbor | 17.2% | 68.3% | 36 of 320 |
| + 2-opt | 7.5% | 49.6% | 118 of 320 |
| + 2-opt + Or-opt | 1.2% | 21.1% | 256 of 320 |
| Simulated annealing | 0.0% | 0.3% | 319 of 320 |

The gap is how much longer the tour is than the optimum. Annealing takes
about 70 ms. The per-size table is in `results/summary.md`.

![Mean gap by method](../results/e3_optimality_gap.png){width=75%}

**Running time of the exact methods**

| Stops | Held-Karp | Brute force |
|---|---|---|
| 8 | 0.3 ms | 2.5 ms |
| 10 | 2.0 ms | 211 ms |
| 13 | 26 ms | not run |
| 15 | 142 ms | not run |

Held-Karp a bit more than doubles with each added stop, as O(k² 2^k)
predicts. Brute force grows about tenfold per stop.

**Larger instances** (no exact answer, so each method is compared with the
best tour any method found)

| Stops | Nearest neighbor | + 2-opt | + Or-opt | Annealing | Annealing time |
|---|---|---|---|---|---|
| 40 | +35.8% | +25.6% | +10.6% | best | 0.08 s |
| 80 | +12.9% | +12.9% | best (tie) | best (tie) | 0.10 s |
| 160 | +15.8% | +14.2% | best (tie) | best (tie) | 0.19 s |

![Exact vs heuristic running time](../results/e4_runtime.png){width=85%}

**Why 2-opt struggles: one-way streets.** I took 40 sets of 10 stops and
ran 2-opt on the real table and on a symmetric copy (each pair gets the
average of its two directions).

| Table | Mean gap | Worst gap | Optimal |
|---|---|---|---|
| Real (one-way streets) | 9.1% | 34.0% | 14 of 40 |
| Symmetric copy | 0.3% | 5.7% | 35 of 40 |

Same stops, same algorithm, a thirty-fold difference. Reversing a piece of
the route means driving its one-way streets the other way, which forces
detours, so most reversals look bad even when the new order is better.
Or-opt moves stops without reversing them, which is why it fixes most of the
problem.

# 8. Testing

123 tests, run with `python -m pytest -q`. They check:

* Dijkstra against Bellman-Ford and Floyd-Warshall on random graphs, and A*
  against Dijkstra on 50 real trips,
* Held-Karp against brute force on symmetric and one-way random tables,
* the O(1) move prices for 2-opt and Or-opt against recomputing the whole
  tour, for every possible move,
* that every heuristic returns a valid tour and never makes it worse, and
  that annealing gives the same result with the same seed,
* that a planned route starts and ends at the depot, passes every stop, and
  only uses real roads in their legal direction,
* that no road segment is shorter than the straight line between its ends,
* the map loader, the SCC filter and the command line, including bad input
  files,
* the demo's planning function, its web server and its page, which must load
  nothing from the internet and only call the server's own endpoints.

I also ran the demo page in a headless browser at 1280 × 760 and 1920 × 1080
to check the steps, layers, zoom, random stops and error messages, with no
console errors.

# 9. Limitations and future work

* **Nearest neighbor** fails when stops lie on both sides of the depot. A
  test with stops at 1, −2, 4, −8 and 16 on a line gives 62 for greedy and 48
  for the optimum, 29% worse. Its worst real instance was 68% above optimal.
* **2-opt and Or-opt** stop at a tour no single move can improve. The worst
  Or-opt case was 21% above optimal (10 stops, seed 10031).
* **Simulated annealing** has no guarantee. 319 of 320 optimal is evidence
  from these instances, not a proof, and above 15 stops I can only compare it
  with the other heuristics.
* **The model is simple:** distances, not travel times (no speed limits,
  traffic or turn costs), stops snap to the nearest road node, and there are
  no time windows or van capacities.
* **The map is small**, because a larger extract couldn't be downloaded from
  the development environment. It still has real one-way streets, and they
  turned out to be the most interesting part.
* **Future work:** travel times instead of distances, delivery time windows,
  a bigger city, and a compiled language for speed (the growth rates would
  stay the same).

# 10. How to run

```
git clone https://github.com/ShafkatKhan19/ai230-project4-
cd ai230-project4-
python -m pip install -r requirements.txt
python -m routeplanner demo
python -m routeplanner plan --deliveries 12 --seed 5
python -m routeplanner plan --stops-file data/sample_stops.csv
python -m pytest -q
python bench/run_benchmarks.py
```

# 11. Use of generative AI

The course policy asks for any AI-assisted work to be disclosed, so here is
how I used it. I used Claude, an AI assistant from Anthropic, a lot on this
project. The full capstone write-up wasn't posted on our course portal, so I
worked from the one-paragraph Project 4 description in the syllabus. I asked
Claude to propose a project that fit it, and I went with its suggestion: a
delivery route planner that uses Dijkstra for road distances and treats the
order of the stops as the traveling salesman problem.

Claude wrote the code, the tests, the benchmark scripts, the browser demo,
this report and the slides. It also picked the map data. It tried New York
first, couldn't download it from its environment, and used the Helsinki
extract that ships with the pyrosm library instead. When plain 2-opt did
badly on one-way streets, it added Or-opt, and it ran all the benchmarks.

My part was choosing the direction and checking the work. Before submitting
I asked for a second full review. That pass reran everything from a clean
copy and caught two mistakes in the first version: some road lengths came
out a few millimeters shorter than the straight line, which technically broke
the A* proof, and the
report overstated the number of Held-Karp steps. Both were fixed and the
benchmarks were rerun. I then asked for a bug check for Windows, which turned
some crashes on bad input files into clear error messages. I ran the demo
myself before submitting. I didn't rewrite the code myself. Claude also
drafted this section at my request, from what I told it about how I worked.
On the last day I asked Claude to redesign the demo page so it is easier to
present, and to rewrite this report in a shorter format, using a report from
another course as an example of the layout.

I'm responsible for everything in this submission, and I expect to be asked
about any part of it in the presentation.

# References

* E. W. Dijkstra. A note on two problems in connexion with graphs. 1959.
* P. E. Hart, N. J. Nilsson, B. Raphael. A formal basis for the heuristic
  determination of minimum cost paths. 1968.
* M. Held, R. M. Karp. A dynamic programming approach to sequencing
  problems. 1962.
* R. M. Karp. Reducibility among combinatorial problems. 1972.
* J. Plesník. The NP-completeness of the Hamiltonian cycle problem in
  planar digraphs with degree bound two. 1979.
* G. A. Croes. A method for solving traveling-salesman problems. 1958
  (2-opt).
* I. Or. Heuristic algorithms for the traveling salesman problem. PhD
  thesis, Northwestern University, 1976 (Or-opt).
* S. Kirkpatrick, C. D. Gelatt, M. P. Vecchi. Optimization by simulated
  annealing. 1983.
* OpenStreetMap contributors. Map data under the Open Database License.
  Extract distributed with the pyrosm library.
