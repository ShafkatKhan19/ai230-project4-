# Benchmark results

Machine: x86_64, Python 3.13.18, Linux. Graph: 1288 nodes, 1949 directed edges.

## E1. Point-to-point shortest paths

|  | Dijkstra (early exit) | A* |
|---|---|---|
| mean nodes settled | 637 | 243 |
| mean time (ms) | 0.299 | 0.224 |

500 random pairs; both always returned the same distance. Full single-source run: Dijkstra 0.42 ms, Bellman-Ford 7.34 ms.

## E2. All-pairs shortest paths

| nodes | edges | Floyd-Warshall (s) | V x Dijkstra (s) |
|---|---|---|---|
| 42 | 82 | 0.001 | 0.001 |
| 85 | 159 | 0.004 | 0.002 |
| 145 | 242 | 0.012 | 0.007 |
| 216 | 334 | 0.033 | 0.016 |

Dijkstra on synthetic grids:

| nodes | edges | ms per run |
|---|---|---|
| 400 | 1520 | 0.18 |
| 1600 | 6240 | 0.77 |
| 3600 | 14160 | 2.4 |
| 6400 | 25280 | 5.07 |
| 10000 | 39600 | 8.4 |
| 19600 | 77840 | 17.17 |

## E3. Gap above optimal (mean % / worst % / instances solved optimally)

| stops | Nearest neighbor | NN + 2-opt | NN + 2-opt + Or-opt | Simulated annealing |
|---|---|---|---|---|
| 6 | 15.33 / 56.8 / 5 | 5.06 / 40.6 / 24 | 0.20 / 6.6 / 36 | 0.00 / 0.0 / 40 |
| 7 | 16.55 / 49.6 / 5 | 7.22 / 49.6 / 18 | 0.38 / 8.9 / 37 | 0.00 / 0.0 / 40 |
| 8 | 18.09 / 61.1 / 4 | 6.21 / 24.5 / 15 | 0.80 / 13.8 / 33 | 0.00 / 0.0 / 40 |
| 9 | 18.19 / 50.8 / 6 | 8.15 / 34.5 / 19 | 0.23 / 4.9 / 36 | 0.00 / 0.0 / 40 |
| 10 | 15.22 / 45.6 / 5 | 6.58 / 32.2 / 18 | 2.01 / 21.1 / 27 | 0.00 / 0.0 / 40 |
| 11 | 18.08 / 39.6 / 4 | 10.35 / 30.4 / 6 | 2.67 / 17.0 / 27 | 0.00 / 0.0 / 40 |
| 12 | 17.08 / 68.3 / 5 | 7.10 / 32.6 / 13 | 0.54 / 8.2 / 33 | 0.00 / 0.0 / 40 |
| 13 | 19.13 / 51.9 / 2 | 9.49 / 33.6 / 5 | 2.93 / 20.7 / 27 | 0.01 / 0.3 / 39 |

Worst case for NN + 2-opt + Or-opt: 21.12% at 10 stops (seed 10031).

## E4. Running time

| stops | Held-Karp (s) | Brute force (s) |
|---|---|---|
| 6 | 0.0001 | 0.0001 |
| 7 | 0.0001 | 0.0004 |
| 8 | 0.0003 | 0.0028 |
| 9 | 0.0008 | 0.0242 |
| 10 | 0.0021 | 0.2188 |
| 11 | 0.0051 | - |
| 12 | 0.0117 | - |
| 13 | 0.0265 | - |
| 14 | 0.0629 | - |
| 15 | 0.1439 | - |


| stops | matrix (s) | Nearest neighbor (s) | NN + 2-opt (s) | NN + 2-opt + Or-opt (s) | Simulated annealing (s) | Nearest neighbor % above best | NN + 2-opt % above best | NN + 2-opt + Or-opt % above best | Simulated annealing % above best |
|---|---|---|---|---|---|---|---|---|---|
| 10 | 0.0054 | 0.0 | 0.0 | 0.0002 | 0.0664 | 17.87 | 10.61 | 0.0 | 0.0 |
| 20 | 0.0105 | 0.0 | 0.0001 | 0.0007 | 0.0709 | 22.14 | 11.4 | 9.38 | 0.0 |
| 40 | 0.0256 | 0.0001 | 0.0005 | 0.0044 | 0.0794 | 29.21 | 19.48 | 5.25 | 0.0 |
| 80 | 0.0679 | 0.0004 | 0.001 | 0.0189 | 0.1098 | 17.78 | 17.78 | 4.32 | 0.0 |
| 120 | 0.1194 | 0.0009 | 0.0036 | 0.0512 | 0.1389 | 19.05 | 10.03 | 0.0 | 0.0 |
| 160 | 0.1862 | 0.0017 | 0.0061 | 0.094 | 0.1897 | 15.8 | 14.21 | 0.0 | 0.0 |

## E5. 2-opt on one-way streets vs a symmetric version of the same stops (10 stops)

| matrix | mean gap % | worst gap % | optimal |
|---|---|---|---|
| real (one-way streets) | 9.08 | 34.0 | 14 |
| symmetrized | 0.31 | 5.7 | 34 |
