# AI 230 Project 4: Delivery Route Planner

Run: `python -m routeplanner demo`

Capstone for AI 230 Introduction to Algorithms (Fall 2026, LIU Brooklyn).

A courier leaves a depot, drops off parcels at a set of addresses, and comes
back. This program finds a short route on a real road network.

It has two layers:

1. **Graph algorithms.** The street map of central Helsinki (OpenStreetMap)
   is a directed weighted graph: 1,288 intersections, 1,949 road segments,
   749 of them one-way. Dijkstra's algorithm (and A*) gives the road
   distance between every pair of stops.
2. **The hard subproblem.** Choosing the order of the stops is the Traveling
   Salesman Problem, which is NP-hard. Exact Held-Karp dynamic programming
   handles up to about 15 stops; beyond that the planner uses heuristics
   (nearest neighbor, 2-opt, Or-opt, simulated annealing), and the
   benchmarks measure how far they are from optimal.

## Quick start

Needs Python 3.11 or newer. The planner itself uses only the standard
library; matplotlib is for maps and plots, pytest for the tests.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m routeplanner demo                                  # live demo in the browser (Ctrl+C to stop)
python -m routeplanner info                                  # map statistics
python -m routeplanner path --seed 1                         # Dijkstra vs A* on one trip
python -m routeplanner plan --deliveries 12 --seed 5         # compare all methods
python -m routeplanner plan --deliveries 40 --map route.png  # bigger route, saves a map
python -m routeplanner plan --stops-file data/sample_stops.csv   # your own addresses (name,lat,lon)
python -m pytest -q                                          # 123 tests
python bench/run_benchmarks.py                               # all report experiments (about 30 s)
python bench/tune_annealing.py                               # how the annealing schedule was picked
```

Example:

```
$ python -m routeplanner plan --deliveries 12 --seed 5
Depot + 12 deliveries on 1288-node road graph (seed 5)
Distance matrix: 13 Dijkstra runs, 6.9 ms

method      length (m)   time (ms)   gap vs optimal
nearest         7396.2        0.02           10.07%
2opt            7396.2        0.03           10.07%
oropt           6881.7        0.37            2.41%
anneal          6719.8       67.24            0.00%
heldkarp        6719.8       28.65            0.00%
```

## Live demo

```bash
python -m routeplanner demo
```

This starts a small web page on your own computer (http://127.0.0.1:8000,
standard library only, no internet needed) and opens it in the browser. It
draws the Helsinki road network. The sidebar walks through three steps:

1. **Choose the stops.** Press **Sample stops** or **Random** (pick how many
   next to it), or click the map to add stops. Click a stop to remove it.
2. **Plan the route.** Press **Plan route**. The page animates the quick
   nearest-neighbor route in orange along the real roads, then the improved
   route in green.
3. **Compare the routes.** The panel shows how much shorter the improved
   route is, both distances as bars, the visiting order, and every method
   side by side under "All methods on these stops".

Up to 12 stops the improved route is Held-Karp's exact answer; with more it
is the best heuristic. The "Map layers and legend" box on the map turns the
roads, stops, place names, each route and the visiting-order badges on and
off. Scroll to zoom, drag to move the map, and the button under the zoom
buttons shows the whole map again. Keys: S sample, R random, P plan, C clear,
F fit map. Options: `--port 8080`, `--no-browser`. Press Ctrl+C in the
terminal to stop it.

The terminal commands above show the same thing as text, if a browser
isn't available.

Methods for `--methods`: `nearest`, `2opt`, `oropt` (2-opt plus Or-opt),
`anneal` (simulated annealing), `heldkarp` (exact, up to 15 deliveries),
`brute` (exact, up to 9 deliveries).

## Layout

```
routeplanner/
  graph.py           RoadGraph (adjacency list), haversine, Kosaraju SCC
  shortest_paths.py  Dijkstra, A*, Bellman-Ford, Floyd-Warshall, distance matrix
  tsp.py             Held-Karp, brute force, nearest neighbor, 2-opt, Or-opt, annealing
  planner.py         pipeline: stops -> distance matrix -> stop order -> full route
  cli.py             command-line interface
  demo.py            live demo: local web server (standard library only)
  demo_page.html     the demo page: draws the map and animates the routes
  plotting.py        route map (matplotlib)
tests/               pytest suite
bench/               benchmark script (everything in results/) and the annealing tuning run
results/             CSV tables, plots and summary.md from the last benchmark run
data/                the road graph as CSV (nodes and edges)
tools/               one-time script that built data/ from raw OpenStreetMap
docs/                technical report, slides (make_slides.py builds them) and defense notes
```

## Data

`data/helsinki_*.csv` was built by `tools/build_dataset.py` from the central
Helsinki OpenStreetMap extract that ships with the open-source pyrosm package
(`pyrosm/data/Helsinki.osm.pbf`). Map data (c) OpenStreetMap contributors,
available under the Open Database License. Only drivable road types are
kept, one-way streets become single directed edges, segment lengths are
rounded up to the centimeter (so no segment is shorter than the straight
line between its ends, which A* relies on), and only the largest
strongly connected component is kept so every stop can be reached from
every other stop.

`data/sample_stops.csv` lists a few central Helsinki landmarks with
approximate coordinates, for the demo. The first row is the depot.
