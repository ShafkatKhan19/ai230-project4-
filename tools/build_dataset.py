"""One-time script: turn an OpenStreetMap extract into the CSV road graph
stored in data/.

You do NOT need to run this to use the project; the CSV files are committed.
It needs the `osmium` package (pip install osmium), which the rest of the
project does not.

Source data: the central-Helsinki OpenStreetMap extract that ships with the
open-source pyrosm package (pyrosm/data/Helsinki.osm.pbf, OSM data
(c) OpenStreetMap contributors, ODbL licence).

Usage:
    python tools/build_dataset.py path/to/Helsinki.osm.pbf data/
"""

import math
import sys
from pathlib import Path

import osmium

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from routeplanner.graph import RoadGraph, haversine_m, largest_scc  # noqa: E402

# Road types a delivery van can drive on. Footways, cycleways, service
# alleys and parking aisles are left out.
DRIVABLE = {
    "motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
    "secondary", "secondary_link", "tertiary", "tertiary_link",
    "unclassified", "residential", "living_street",
}


class WayCollector(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.ways = []      # list of (node_ref_list, direction) ; direction 1, -1 or 0 (both)

    def way(self, w):
        highway = w.tags.get("highway")
        if highway not in DRIVABLE:
            return
        oneway = w.tags.get("oneway", "no")
        if oneway in ("yes", "true", "1") or w.tags.get("junction") == "roundabout" \
                or highway in ("motorway",):
            direction = 1
        elif oneway == "-1":
            direction = -1
        else:
            direction = 0
        refs = [n.ref for n in w.nodes]
        if len(refs) >= 2:
            self.ways.append((refs, direction))


class NodeCollector(osmium.SimpleHandler):
    def __init__(self, wanted):
        super().__init__()
        self.wanted = wanted
        self.coords = {}

    def node(self, n):
        if n.id in self.wanted:
            self.coords[n.id] = (n.location.lat, n.location.lon)


def main(pbf: str, out_dir: str) -> None:
    ways = WayCollector()
    ways.apply_file(pbf)
    wanted = {ref for refs, _ in ways.ways for ref in refs}
    nodes = NodeCollector(wanted)
    nodes.apply_file(pbf)

    g = RoadGraph()
    index = {}
    for osm_id, (lat, lon) in nodes.coords.items():
        # round coordinates exactly as they will be written to the CSV
        index[osm_id] = g.add_node(round(lat, 7), round(lon, 7), osm_id)

    for refs, direction in ways.ways:
        for a, b in zip(refs, refs[1:]):
            if a not in index or b not in index:
                continue        # node outside the extract boundary
            u, v = index[a], index[b]
            # Round the length UP to the centimeter. The CSV keeps 2 decimals, and
            # rounding down could make a segment a few millimeters shorter than the
            # straight line between its ends, which would break A*'s guarantee.
            length = math.ceil(haversine_m(g.lat[u], g.lon[u], g.lat[v], g.lon[v]) * 100) / 100
            if direction in (0, 1):
                g.add_edge(u, v, length)
            if direction in (0, -1):
                g.add_edge(v, u, length)

    print(f"raw graph: {g.num_nodes} nodes, {g.num_edges} edges")
    g = largest_scc(g)
    print(f"largest strongly connected component: {g.num_nodes} nodes, {g.num_edges} edges")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    g.save_csv(out / "helsinki_nodes.csv", out / "helsinki_edges.csv")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] in ("-h", "--help"):
        raise SystemExit("usage: python tools/build_dataset.py path/to/extract.osm.pbf data/")
    main(sys.argv[1], sys.argv[2])
