---
title: "Project 4 Capstone: A Delivery Route Planner on a Real Road Network"
subtitle: "AI 230 Introduction to Algorithms, Fall 2026, Prof. Yair Chaya"
author: "Shafkat Khalek Khan"
date: "December 2026"
---

# 1. Summary

I built a delivery route planner. A courier starts at a depot, visits a set
of delivery addresses, and returns. The program works on the real street
map of central Helsinki from OpenStreetMap: 1,288 road points and 1,949
directed road segments, 749 of which are one-way.

The work splits into two problems of very different difficulty:

* **Road distance between two stops** is a shortest-path problem. Dijkstra's
  algorithm solves it exactly in O((V + E) log V), well under a millisecond
  on this map. I also implemented A*, Bellman-Ford and Floyd-Warshall to
  compare.
* **The order to visit the stops** is the Traveling Salesman Problem (TSP),
  which is NP-hard. Held-Karp dynamic programming solves it exactly in
  O(k² 2^k) time, which is fine up to about 15 stops. For more stops I use
  heuristics: nearest neighbor, 2-opt, Or-opt and simulated annealing.

The main findings:

1. Nearest neighbor alone is 15 to 19% longer than optimal on average.
2. Plain 2-opt, the textbook TSP improvement, only gets to 5 to 10% above
   optimal here. The reason is one-way streets: 2-opt reverses part of the
   route, and on a one-way street the reversed part costs something
   different. On a symmetric version of the same stops, 2-opt's average gap
   drops from 9.1% to 0.3%.
3. Adding Or-opt moves (which move stops without reversing anything) brings
   the average gap under 3%. Simulated annealing found the exact optimum on
   319 of 320 test instances (the other was 0.3% off) in about 70 ms.

Everything is in a Git repository with a 120-test suite, a command-line and
browser demo, a benchmark script that regenerates every result in Section 6, and the
small tuning script behind the annealing settings.

# 2. Problem and requirements

The syllabus asks for an application driven by graph algorithms that
contains at least one computationally hard subproblem handled by a
heuristic. I chose routing because it uses both halves of the second half
of the course: shortest paths (Week 13) and intractability, approximation
and heuristics (Weeks 14 and 15).

Input: a road map and a list of stops, the first of which is the depot.
Output: an order to visit the stops, the full turn-by-turn path on the road
graph, and its length in meters. The route must only use real roads in
their legal direction, must visit every stop, and must end at the depot.

# 3. System design

The planner is a pipeline of four steps (`routeplanner/planner.py`):

1. **Snap stops to the graph.** Each address becomes its nearest road node.
2. **Distance matrix.** Run Dijkstra once from each of the k stops. Each run
   stops as soon as all the other stops are settled. This gives a k × k
   matrix D, where D[i][j] is the road distance from stop i to stop j, plus
   the actual path for each pair.
3. **Order the stops.** Solve the TSP on D with the chosen method.
4. **Stitch the route.** Join the stored paths for consecutive stops into
   one node-by-node route, which can be drawn on a map.

The split matters. Step 2 is the only part that touches the big graph, and
it is polynomial. Step 3 is the hard part, but it only ever sees a small
k × k matrix, so the map size and the number of stops are separate concerns.

## 3.1 Data

The graph comes from the central Helsinki OpenStreetMap extract that ships
with the open-source pyrosm library. `tools/build_dataset.py` reads it once
and writes two CSV files to `data/`, so the planner itself needs nothing
beyond the Python standard library. The script:

* keeps only roads a van can drive on (motorway down to residential and
  living streets; no footpaths, cycleways or service alleys),
* turns each road into directed edges, one direction only for one-way
  streets and roundabouts,
* weights each edge by its length in meters (great-circle distance between
  its endpoints), rounded up to the centimeter. Rounding down could make a
  segment a few millimeters shorter than the straight line between its
  ends, and A* (Section 4.2) needs that never to happen,
* keeps only the largest **strongly connected component**, found with
  Kosaraju's algorithm. Without this, some stops would be reachable but
  impossible to drive back from. It removed 154 of 1,442 nodes.

The map is about 1.0 km by 1.7 km. It is small because I could not download
a larger extract from this development environment, but it is a real
network with real one-way streets, and the one-way streets turned out to be
the most interesting part of the project. For the scaling experiment in
Section 6.2 I also generate synthetic street grids of up to 19,600 nodes.

## 3.2 Graph representation

`RoadGraph` (`routeplanner/graph.py`) stores an adjacency list:
`adj[u]` is a Python list of `(v, length)` pairs. Nodes are renumbered
0..n-1, so distances, parents and visited flags are plain lists instead of
dictionaries. An adjacency list uses O(V + E) memory. A road network is
very sparse (here E ≈ 1.5 V), so an adjacency matrix would waste almost all
of its V² entries.

# 4. Shortest paths

## 4.1 Dijkstra

Dijkstra keeps a binary heap of (tentative distance, node). It repeatedly
pops the closest unsettled node and relaxes its outgoing edges. I use
Python's `heapq` with lazy deletion: instead of a decrease-key operation, a
better distance is pushed as a new entry and stale entries are skipped when
popped. The heap holds at most E entries, so the running time stays
O((V + E) log V).

Correctness relies on non-negative weights: when a node is popped, no
shorter path to it can be found later, because every other path would have
to pass through a node that is at least as far away. The same fact makes the
early exit safe: once all target stops have been popped, their distances are
final and the search can stop.

## 4.2 A*

A* changes only the heap priority, to distance so far + straight-line
distance to the target. A road segment is never shorter than the straight
line between its endpoints, so this estimate never overestimates
(admissible) and satisfies the triangle inequality (consistent). With a
consistent estimate A* returns exactly the same answer as Dijkstra, but it
explores toward the target instead of in all directions.

A* only helps for single trips. To fill the distance matrix I need
distances from each stop to all the others at once, and that is what
Dijkstra with a target set does in a single run.

## 4.3 Bellman-Ford and Floyd-Warshall

Bellman-Ford relaxes every edge up to V − 1 times, O(VE). It is slower, but
it uses a completely different idea and still works with negative weights,
so the tests use it as an independent check on Dijkstra.

Floyd-Warshall computes all pairs in O(V³) with three nested loops. On a
sparse graph, running Dijkstra from every node costs O(V (V + E) log V),
which is much less than V³ when E is close to V. Section 6.2 measures this.

# 5. The hard subproblem: ordering the stops

## 5.1 Why it is hard

Ordering the stops is the TSP: find the shortest closed tour that visits
every stop once. The decision version ("is there a tour of length at most
L?") is NP-complete. It is in NP because a proposed tour can be checked in
O(k) time. It is NP-hard by a reduction from Hamiltonian Cycle, one of
Karp's original NP-complete problems:

> Given a directed graph H with n vertices, build a TSP instance on the same
> n vertices with D[i][j] = 1 if H has the edge i → j and D[i][j] = 2
> otherwise. H has a Hamiltonian cycle if and only if this instance has a
> tour of length at most n, because a tour of length n can only use
> weight-1 edges, which are exactly the edges of H.

The reduction takes O(n²) time, so a polynomial-time TSP algorithm would
give a polynomial-time Hamiltonian Cycle algorithm, and P would equal NP.

Two details make the reduction fit the kind of input my planner takes. My
matrices are asymmetric (one-way streets), and the reduction works for
directed graphs. My matrices also satisfy the triangle inequality, because
every entry is a shortest-path distance. The weights 1 and 2 satisfy it too
(1 + 1 ≥ 2), so the problem stays NP-hard even with that extra structure.
In fact the matrix built in the reduction is itself the shortest-path
matrix of a directed graph (the complete graph with those weights), so
"TSP on road-style shortest-path distances" is NP-hard in general.

Two honest limits on this claim. First, NP-hardness is about the worst case
over all inputs. It does not say every Helsinki instance is hard, and small
ones clearly are not. Second, real road maps are close to planar. That does
not make the problem easy: Hamiltonian Cycle is still NP-complete on planar
directed graphs (Plesník, 1979).

## 5.2 Exact algorithms (small k only)

**Brute force** tries all (k − 1)! orders of the non-depot stops. At 10
stops that is 362,880 tours and about 0.2 s; at 13 it would be 479 million.

**Held-Karp** is dynamic programming over subsets. Let best[S][j] be the
length of the shortest path that starts at the depot, visits exactly the
stops in set S, and ends at j. Then

best[S][j] = min over i in S − {j} of best[S − {j}][i] + D[i][j],

with best[{j}][j] = D[0][j], and the optimal tour is the minimum over j of
best[all][j] + D[j][0]. The sets are stored as bitmasks. There are 2^(k−1)
sets and k − 1 end stops, and each entry looks at up to k − 1 predecessors,
so time is O(k² 2^k) and memory is O(k 2^k). It is still exponential, but at
13 stops the inner loop runs 2^12 × 12 × 12, about 590,000 times, instead
of checking 479 million tours.

I use Held-Karp as the ground truth for measuring the heuristics.

## 5.3 Heuristics

None of these come with a guarantee. Section 7 explains why I did not use an
approximation algorithm with a proven bound.

**Nearest neighbor** (O(k²)). From the current stop, go to the closest stop
not yet visited. It is a greedy algorithm, and like the greedy failures we
studied in Project 3, early cheap choices can leave a long trip home at the
end.

**2-opt** (O(k²) moves per pass). Take a tour and try reversing every
segment tour[i..j]. If a reversal makes the tour shorter, keep it, and
repeat until no reversal helps. On a symmetric matrix the change only
involves two edges, so it is priced in O(1). On my asymmetric matrix the
inside of the reversed segment is now driven backwards and costs something
different. I handle this with two prefix-sum arrays, the cost of the tour
up to each position driven forwards and driven backwards. The cost of any
segment in either direction is then a subtraction, so each move is still
priced in O(1). After an accepted move the prefix sums are rebuilt in O(k).

**Or-opt** (O(k²) moves per pass). Cut out a run of 1 to 3 consecutive
stops and paste it somewhere else, keeping its direction. Because nothing is
reversed, it is not affected by one-way streets. The planner's `oropt`
method alternates 2-opt and Or-opt until neither helps.

**Simulated annealing.** Each step proposes a random 2-opt or Or-opt move.
Improvements are always accepted; a move that makes the tour longer by Δ is
accepted with probability e^(−Δ/T). The temperature T starts at about one
average leg and shrinks geometrically to 0.1% of that over 60,000 steps, so
early on the search can climb out of a local optimum and later it settles.
It starts from the Or-opt tour, keeps the best tour seen, and finishes with
one more round of local search. The random generator is seeded, so results
are reproducible.

I picked the temperature schedule with a small tuning run
(`bench/tune_annealing.py`) on 15 instances of 12 deliveries plus the
depot. With 60,000 steps and the starting temperature at 5% of an average
leg, the average gap was 2.7%; at 30%, 1.3%; at 100%, 0.0%. These tuning
instances use different random seeds from the 320 test instances in
Section 6.3, so the tuning does not leak into the results.

# 6. Results

All runs were on a cloud VM (Intel Xeon, 2.3 GHz, Python 3.13). The raw
tables are in `results/` and come from `python bench/run_benchmarks.py`.
Random choices are seeded, so the gaps and node counts reproduce exactly.
Times vary by machine, and by about 10% between runs on the same machine.

## 6.1 Dijkstra vs A* (500 random trips)

|  | Dijkstra (early exit) | A* |
|---|---|---|
| mean nodes settled | 637 | 243 |
| mean time per trip | 0.30 ms | 0.22 ms |

![Nodes settled per query](../results/e1_dijkstra_vs_astar.png){width=70%}

Both returned the same distance on all 500 trips. A* settles 62% fewer
nodes but is only about 25% faster. This is the gap between the model and
the machine we discussed in Project 1: the count of operations is not the
whole cost. Each A* step computes a haversine distance, which uses several
trigonometric functions and is much more expensive than an addition.

A full single-source Dijkstra takes 0.44 ms. Bellman-Ford takes 7.2 ms on
the same graph, about 16 times slower.

## 6.2 All-pairs and scaling

| nodes | edges | Floyd-Warshall | V × Dijkstra |
|---|---|---|---|
| 216 | 334 | 0.033 s | 0.016 s |
| 1,288 (full map) | 1,949 | 3.4 s | 0.55 s |

On the full map, Floyd-Warshall is about 6 times slower, and the gap grows
with size because it is cubic. The planner never needs all pairs anyway: it
only needs the k × k matrix between stops, which takes 7 ms for 13 stops
and 0.18 s for 160 stops.

On synthetic street grids, one Dijkstra run went from 0.9 ms (1,600 nodes)
to 17.8 ms (19,600 nodes): about 12 times the nodes and 20 times the time.
That is a little more than linear, which fits O((V + E) log V). (The
smallest grid is left out of this ratio because at a fraction of a
millisecond the timer noise is too large.)

![All-pairs comparison and Dijkstra scaling](../results/e2_all_pairs_and_scaling.png)

## 6.3 How close the heuristics get to optimal

For each size from 6 to 13 stops (including the depot), I generated 40
random instances on the map, solved each exactly with Held-Karp, and
measured each heuristic's gap: how much longer its tour is than the optimum.

| stops | Nearest neighbor | NN + 2-opt | NN + 2-opt + Or-opt | Simulated annealing |
|---|---|---|---|---|
| 6 | 15.3 / 56.8 / 5 | 5.1 / 40.6 / 24 | 0.2 / 6.6 / 36 | 0.0 / 0.0 / 40 |
| 8 | 18.1 / 61.1 / 4 | 6.2 / 24.5 / 15 | 0.8 / 13.8 / 33 | 0.0 / 0.0 / 40 |
| 10 | 15.2 / 45.6 / 5 | 6.6 / 32.2 / 18 | 2.0 / 21.1 / 27 | 0.0 / 0.0 / 40 |
| 12 | 17.1 / 68.3 / 5 | 7.1 / 32.6 / 13 | 0.5 / 8.2 / 33 | 0.0 / 0.0 / 40 |
| 13 | 19.1 / 51.9 / 2 | 9.5 / 33.6 / 5 | 2.9 / 20.7 / 27 | 0.01 / 0.3 / 39 |

Each cell is mean gap % / worst gap % / number of the 40 instances solved
optimally. The full table for all sizes is in `results/summary.md`.

![Mean gap by method](../results/e3_optimality_gap.png){width=75%}

## 6.4 Running time

| stops | Held-Karp | Brute force |
|---|---|---|
| 8 | 0.3 ms | 2.5 ms |
| 10 | 2.0 ms | 211 ms |
| 13 | 26 ms | not run |
| 15 | 142 ms | not run |

Held-Karp roughly doubles, and a bit more, with each added stop, as
O(k² 2^k) predicts. Extending the trend, 20 stops would take several seconds
and 25 stops would need hundreds of millions of table entries, more memory
than a laptop has. Brute force grows about tenfold per stop.

For bigger instances, where no exact answer is available, I compare each
heuristic to the best tour any of them found:

| stops | NN | NN + 2-opt | + Or-opt | Annealing | annealing time |
|---|---|---|---|---|---|
| 40 | +35.8% | +25.6% | +10.6% | best | 0.08 s |
| 80 | +12.9% | +12.9% | best (tie) | best (tie) | 0.10 s |
| 160 | +15.8% | +14.2% | best (tie) | best (tie) | 0.19 s |

![Exact vs heuristic running time](../results/e4_runtime.png)

All heuristics finish in under 0.2 s even at 160 stops, which is about the
same time it takes to build the distance matrix. At these sizes "best" only
means best of the four; nothing here proves it is optimal.

## 6.5 Why 2-opt struggles: one-way streets

To test my explanation for 2-opt's weak results, I took 40 sets of 10 stops
and built two matrices for each: the real one, and a symmetric one where
each pair gets the average of its two directions.

| matrix | mean gap | worst gap | solved optimally |
|---|---|---|---|
| real (one-way streets) | 9.1% | 34.0% | 14 of 40 |
| symmetrized | 0.3% | 5.7% | 35 of 40 |

Same stops, same algorithm, a thirty-fold difference in average gap. On the
real map, reversing a segment that runs along one-way streets forces a
detour around the block for every street in that segment, so most
reversals look bad even when the new order would be better. Or-opt moves
stops without reversing them, which is why it fixes most of the problem.

# 7. When the heuristics fail, and what I did not do

* **Nearest neighbor** fails whenever stops lie on both sides of the depot.
  A test builds stops at positions 1, −2, 4, −8 and 16 on a line with the
  depot at 0. Greedy zig-zags across the depot (length 62) while the
  optimum goes out one side and back the other (length 48), 29% worse. The
  worst real instance was 68% above optimal.
* **2-opt and Or-opt** stop at a local optimum: a tour no single move can
  improve. The worst Or-opt result was 21% above optimal (10 stops, seed
  10031), where fixing the tour needs several moves at once and each one
  alone makes it longer.
* **Simulated annealing** has no guarantee at all. It found the optimum on
  319 of 320 instances, but that is evidence from these instances, not a
  proof, and it depends on the temperature schedule I tuned. For more than
  15 stops I cannot check it against the true optimum, only against the
  other heuristics.
* **Why no approximation algorithm with a guarantee?** The well-known
  bounds (the MST double-tree 2-approximation and Christofides' 1.5) need a
  symmetric matrix. My matrix is asymmetric. The constant-factor algorithms
  known for the asymmetric version are far too complex for this project.
  Symmetrizing the matrix to use them would plan routes that drive the
  wrong way down one-way streets, so I chose measured heuristics instead.

Other limitations: weights are distances, not travel times (no speed
limits, traffic or turn costs); stops snap to the nearest road node rather
than an exact address; there are no delivery time windows or van
capacities; and the map is small. Python is also slow, so the absolute
times would be much lower in a compiled language, though the growth rates
would stay the same.

# 8. Testing

The test suite (`tests/`, 123 tests, `python -m pytest`) checks:

* Dijkstra against Bellman-Ford and Floyd-Warshall on random graphs,
* A* against Dijkstra on 50 real trips, and that A* settles fewer nodes,
* Held-Karp against brute force on symmetric and asymmetric random
  matrices, and that its reported cost matches the tour it returns,
* the O(1) move prices for 2-opt and Or-opt against recomputing the whole
  tour cost, for every possible move,
* that every heuristic returns a valid tour and never makes a tour worse,
* that annealing gives the same result with the same seed,
* that planned routes start and end at the depot, pass every stop, and use
  only roads that exist in their legal direction, with length equal to the
  sum of the segments driven,
* that no road segment is shorter than the straight line between its ends
  (the condition A* needs),
* the map loader, the SCC filter and the command-line interface,
  including planning from a file of your own stop coordinates,
* the live demo's planning function, its local web server and its page (which must load nothing from the internet), including
  that bad input is rejected.

# 9. How to run

```
python -m pip install -r requirements.txt
python -m routeplanner demo
python -m routeplanner info
python -m routeplanner path --seed 1
python -m routeplanner plan --deliveries 12 --seed 5
python -m routeplanner plan --deliveries 40 --map route.png
python -m routeplanner plan --stops-file data/sample_stops.csv
python -m pytest -q
python bench/run_benchmarks.py
python bench/tune_annealing.py
```

# 10. Use of generative AI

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
