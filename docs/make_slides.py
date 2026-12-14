"""Build docs/slides.pptx: a short, picture-first deck for a general audience.

    pip install python-pptx      # only needed to rebuild the slides
    python docs/make_slides.py

Every picture is drawn here from data/ and results/ (run bench/run_benchmarks.py
first if results/ is missing). The detail and the numbers live in the
speaker notes, so the slides themselves stay simple.
"""

from __future__ import annotations

import csv
import heapq
import math
import random
import statistics
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.text import PP_ALIGN  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from routeplanner import demo, planner  # noqa: E402
from routeplanner.shortest_paths import distance_matrix  # noqa: E402

RES = ROOT / "results"
IMG = ROOT / "docs" / "slide_images"
IMG.mkdir(exist_ok=True)

# same colours as the live demo
NAVY, BLUE, ORANGE, GREEN, ROAD, MUTED = "#1f2a44", "#2f6fd6", "#f08a24", "#12a05c", "#c3c9d4", "#5b6478"
rgb = lambda h: RGBColor.from_string(h.lstrip("#"))
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 15})

g = planner.load_helsinki()
LAT_MAX = max(g.lat)
LON_MIN = min(g.lon)
COS = math.cos(math.radians((min(g.lat) + LAT_MAX) / 2))
X = [(lon - LON_MIN) * COS * 111320 for lon in g.lon]
Y = [(lat - min(g.lat)) * 110540 for lat in g.lat]


# ---------------------------------------------------------------- pictures
def roads(ax, lw=1.2, color=ROAD):
    seen = set()
    for u in range(g.num_nodes):
        for v, _ in g.adj[u]:
            if (v, u) in seen:
                continue
            seen.add((u, v))
            ax.plot([X[u], X[v]], [Y[u], Y[v]], color=color, lw=lw, solid_capstyle="round", zorder=1)


def route_line(ax, path, color, lw=4.5, alpha=1.0, z=3):
    ax.plot([X[u] for u in path], [Y[u] for u in path], color=color, lw=lw, alpha=alpha,
            solid_joinstyle="round", solid_capstyle="round", zorder=z)


def markers(ax, stops, labels=None, size=1.0):
    for i, node in enumerate(stops):
        if i == 0:
            ax.scatter(X[node], Y[node], s=420 * size, marker="s", color=NAVY, edgecolor="white", lw=2, zorder=6)
            ax.text(X[node], Y[node], "D", color="white", ha="center", va="center", weight="bold",
                    fontsize=13 * size, zorder=7)
        else:
            ax.scatter(X[node], Y[node], s=380 * size, color=BLUE, edgecolor="white", lw=2, zorder=6)
            ax.text(X[node], Y[node], str(i), color="white", ha="center", va="center", weight="bold",
                    fontsize=12 * size, zorder=7)
        if labels:
            ax.annotate(labels[i], (X[node], Y[node]), xytext=(11, -4 if i else 9), textcoords="offset points",
                        fontsize=12, color=NAVY, weight="bold", zorder=8,
                        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))


def frame(ax, xlim=None, ylim=None):
    ax.set_aspect("equal")
    ax.axis("off")
    if xlim:
        ax.set_xlim(*xlim)
    if ylim:
        ax.set_ylim(*ylim)


def save(fig, name):
    path = IMG / name
    fig.savefig(path, dpi=200, bbox_inches="tight", pad_inches=0.05, facecolor="white")
    plt.close(fig)
    return path


SAMPLE = demo.sample_stops(g)
STOPS, NAMES = SAMPLE["stops"], SAMPLE["names"]
RESULT = demo.plan(g, STOPS)                # same call the live demo makes
QUICK_KM = RESULT["quick"]["length_m"] / 1000
BEST_KM = RESULT["best"]["length_m"] / 1000
SAVING = RESULT["saving_pct"]

# zoom window around the sample stops, used by several pictures
xs, ys = [X[s] for s in STOPS], [Y[s] for s in STOPS]
ZX = (min(xs) - 260, max(xs) + 260)
ZY = (min(ys) - 230, max(ys) + 230)


def pic_title_map():
    fig, ax = plt.subplots(figsize=(6, 7))
    roads(ax)
    route_line(ax, RESULT["best"]["path"], GREEN, lw=5)
    markers(ax, STOPS)
    frame(ax, ZX, ZY)
    return save(fig, "title_route.png")


def pic_problem():
    fig, ax = plt.subplots(figsize=(6, 7))
    roads(ax)
    markers(ax, STOPS, labels=["Depot"] + [""] * (len(STOPS) - 1))
    frame(ax, ZX, ZY)
    return save(fig, "problem_stops.png")


def road_chains():
    """Merge the points along a road into one line between two real intersections.
    Returns (path, length_m, one_way) for each road; a one-way road runs along `path`."""
    w_of = {(u, v): w for u in range(g.num_nodes) for v, w in g.adj[u]}
    nb = [set() for _ in range(g.num_nodes)]
    for u, v in w_of:
        nb[u].add(v)
        nb[v].add(u)
    is_cross = [len(n) != 2 for n in nb]
    chains, seen = [], set()
    for a in range(g.num_nodes):
        if not is_cross[a]:
            continue
        for b in nb[a]:
            path = [a, b]
            while not is_cross[path[-1]] and path[-1] != a:
                nxt = [x for x in nb[path[-1]] if x != path[-2]]
                path.append(nxt[0])
            key = tuple(path) if path[0] <= path[-1] else tuple(reversed(path))
            if key in seen:
                continue
            seen.add(key)
            fwd = all((x, y) in w_of for x, y in zip(path, path[1:]))
            back = all((y, x) in w_of for x, y in zip(path, path[1:]))
            if not fwd and back:
                path, fwd, back = path[::-1], True, False
            if not fwd:
                continue                      # mixed directions: rare, leave it out of the picture
            chains.append((path, sum(w_of[(x, y)] for x, y in zip(path, path[1:])), not back))
    return chains, is_cross


def pic_graph():
    """A corner of the map (the street grid south of Esplanadi) as dots and arrows."""
    cx, cy, bx, by = 770, 300, 250, 180
    near = lambda u: abs(X[u] - cx) < bx and abs(Y[u] - cy) < by
    chains, is_cross = road_chains()
    fig, ax = plt.subplots(figsize=(8.4, 6.0))
    label, dots = None, set()
    for path, length, one_way in chains:
        if not (near(path[0]) or near(path[-1])):
            continue
        dots.update(u for u in (path[0], path[-1]) if near(u))
        xs, ys = [X[u] for u in path], [Y[u] for u in path]
        ax.plot(xs, ys, color=ORANGE if one_way else "#8a93a6", lw=3.4, zorder=2, solid_capstyle="round")
        mid = len(path) // 2
        if one_way:
            a, b = (path[mid - 1], path[mid]) if mid > 0 else (path[0], path[1])
            mx, my = (X[a] + X[b]) / 2, (Y[a] + Y[b]) / 2
            dx, dy = X[b] - X[a], Y[b] - Y[a]
            n = math.hypot(dx, dy) or 1
            ax.add_patch(FancyArrowPatch((mx - dx / n * 14, my - dy / n * 14), (mx + dx / n * 14, my + dy / n * 14),
                                         arrowstyle="-|>", mutation_scale=30, lw=0, color=ORANGE, zorder=3))
        elif near(path[0]) and near(path[-1]) and (label is None or length > label[1]):
            label = ((sum(xs) / len(xs), sum(ys) / len(ys)), length)
    ax.scatter([X[u] for u in dots], [Y[u] for u in dots], s=130, color=NAVY, zorder=4,
               edgecolor="white", lw=1.5)
    if label:
        (mx, my), w = label
        ax.annotate(f"{w:.0f} m", (mx, my), xytext=(0, 0), textcoords="offset points", ha="center", va="center",
                    fontsize=20, weight="bold", color=NAVY, zorder=5,
                    bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#8a93a6"))
    ax.set_xlim(cx - bx, cx + bx)
    ax.set_ylim(cy - by, cy + by)
    ax.set_aspect("equal")
    ax.axis("off")
    return save(fig, "graph_zoom.png")


def settled_order(source, target, use_astar):
    """Nodes in the order Dijkstra or A* settles them (for the picture only)."""
    dist = {source: 0.0}
    done, order = set(), []
    h = (lambda v: g.straight_line_m(v, target)) if use_astar else (lambda v: 0.0)
    heap = [(h(source), source)]
    while heap:
        _, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        order.append(u)
        if u == target:
            break
        for v, w in g.adj[u]:
            nd = dist[u] + w
            if nd < dist.get(v, math.inf):
                dist[v] = nd
                heapq.heappush(heap, (nd + h(v), v))
    return order


def pic_search():
    rng = random.Random(1)                     # the same trip as `routeplanner path --seed 1`
    s, t = rng.sample(range(g.num_nodes), 2)
    D, legs = distance_matrix(g, [s, t])
    path = legs[0][1]
    fig, axes = plt.subplots(1, 2, figsize=(11, 6.2))
    counts = {}
    first = settled_order(s, t, False)
    pts = first + path
    lim = ((min(X[u] for u in pts) - 60, max(X[u] for u in pts) + 60),
           (min(Y[u] for u in pts) - 60, max(Y[u] for u in pts) + 60))
    for ax, use_astar, name in ((axes[0], False, "Dijkstra"), (axes[1], True, "A*")):
        roads(ax, lw=1.0)
        seen = settled_order(s, t, use_astar)
        counts[name] = len(seen)
        ax.scatter([X[u] for u in seen], [Y[u] for u in seen], s=16, color="#8fb4f0", zorder=2)
        route_line(ax, path, NAVY, lw=4)
        for node, lab, col in ((s, "Start", GREEN), (t, "Goal", "#d6452f")):
            ax.scatter(X[node], Y[node], s=300, color=col, edgecolor="white", lw=2, zorder=6)
            ax.annotate(lab, (X[node], Y[node]), xytext=(12, 4), textcoords="offset points", fontsize=15,
                        weight="bold", color=col, zorder=7,
                        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.9))
        ax.set_title(name, fontsize=22, weight="bold", color=NAVY)
        frame(ax, *lim)
    fig.tight_layout()
    return save(fig, "search_compare.png"), counts, D[0][1]


def pic_explosion():
    ns = [5, 10, 15, 20]
    vals = [math.factorial(n) for n in ns]
    words = ["120", "3.6 million", "1.3 trillion", "2.4 quintillion"]
    fig, ax = plt.subplots(figsize=(8, 5.6))
    bars = ax.bar([f"{n} stops" for n in ns], vals, color=[BLUE, BLUE, ORANGE, "#d6452f"], width=0.62)
    ax.set_yscale("log")
    ax.set_ylim(1, 1e21)
    for b, w in zip(bars, words):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() * 2.5, w, ha="center", va="bottom",
                fontsize=19, weight="bold", color=NAVY)
    ax.set_yticks([])
    ax.minorticks_off()
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="x", labelsize=19, length=0)
    ax.set_ylabel("possible routes (each step is 1000x)", fontsize=15, color=MUTED)
    return save(fig, "routes_explode.png")


def pic_before_after():
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 6.8))
    for ax, key, col, title in ((axes[0], "quick", ORANGE, f"Quick guess: {QUICK_KM:.1f} km"),
                                (axes[1], "best", GREEN, f"Fixed: {BEST_KM:.1f} km")):
        roads(ax, lw=1.0)
        route_line(ax, RESULT[key]["path"], col, lw=5)
        markers(ax, STOPS, size=0.85)
        ax.set_title(title, fontsize=22, weight="bold", color=col)
        frame(ax, ZX, ZY)
    fig.tight_layout()
    return save(fig, "before_after.png")


def pic_demo():
    fig, ax = plt.subplots(figsize=(6, 7))
    roads(ax)
    route_line(ax, RESULT["quick"]["path"], ORANGE, lw=8, alpha=0.35, z=2)
    route_line(ax, RESULT["best"]["path"], GREEN, lw=4.5)
    markers(ax, STOPS)
    frame(ax, ZX, ZY)
    return save(fig, "demo_map.png")


def gap_means():
    rows = list(csv.DictReader(open(RES / "e3_optimality_gap.csv", newline="")))
    out = {}
    for m in ("nearest", "2opt", "oropt", "anneal"):
        vals = [float(r[f"{m}_gap_pct"]) for r in rows]
        out[m] = (statistics.mean(vals), sum(v < 1e-9 for v in vals), len(vals))
    return out


def pic_results(gaps):
    labels = ["Quick guess\n(nearest\nneighbor)", "+ 2-opt", "+ Or-opt", "Simulated\nannealing"]
    vals = [gaps[m][0] for m in ("nearest", "2opt", "oropt", "anneal")]
    fig, ax = plt.subplots(figsize=(10, 5.4))
    bars = ax.bar(labels, vals, color=[ORANGE, "#f5b26b", "#7fcf9f", GREEN], width=0.55)
    for b, v in zip(bars, vals):
        txt = "best route" if v < 0.05 else f"{v:.0f}% longer"
        ax.text(b.get_x() + b.get_width() / 2, v + 0.4, txt, ha="center", va="bottom", fontsize=18,
                weight="bold", color=NAVY)
    ax.set_ylim(0, max(vals) * 1.3)
    ax.set_yticks([])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="x", labelsize=16, length=0)
    ax.set_ylabel("how much longer than the best route", fontsize=15, color=MUTED)
    return save(fig, "results_gap.png")


# ---------------------------------------------------------------- slides
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
W = 13.333


def text(slide, x, y, w, h, lines, size=26, color=NAVY, bold=False, align=None, space=14):
    tf = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        if isinstance(line, tuple):            # (text, size, color, bold)
            t, sz, col, b = line
        else:
            t, sz, col, b = line, size, color, bold
        p.text = t
        p.font.size = Pt(sz)
        p.font.color.rgb = rgb(col)
        p.font.bold = b
        p.space_after = Pt(space)
        if align:
            p.alignment = align
    return tf


def new_slide(title, notes):
    s = prs.slides.add_slide(BLANK)
    bar = s.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(0.14))
    bar.fill.solid()
    bar.fill.fore_color.rgb = rgb(GREEN)
    bar.line.fill.background()
    if title:
        text(s, 0.6, 0.35, W - 1.2, 1.0, [title], size=38, bold=True)
    s.notes_slide.notes_text_frame.text = notes
    return s


def picture(slide, path, x, y, w=None, h=None):
    kw = {}
    if w:
        kw["width"] = Inches(w)
    if h:
        kw["height"] = Inches(h)
    return slide.shapes.add_picture(str(path), Inches(x), Inches(y), **kw)


def fit_picture(slide, path, x, y, w, h):
    """Largest picture that fits in the box, centred in it."""
    from PIL import Image
    iw, ih = Image.open(path).size
    scale = min(w / iw, h / ih)
    pw, ph = iw * scale, ih * scale
    return picture(slide, path, x + (w - pw) / 2, y + (h - ph) / 2, w=pw)


gaps = gap_means()
search_png, counts, trip_m = pic_search()

# 1. title
s = new_slide(None, (
    "Hi, I'm Shafkat. My project is a delivery route planner. A delivery van leaves a depot, drops off "
    "parcels at several addresses and comes back, and the program finds a short route on a real city map. "
    "It brings together two big ideas from the course: shortest paths, which are easy, and the Traveling "
    "Salesman Problem, which is hard."))
text(s, 0.7, 1.5, 5.6, 2.0, ["Delivery", "Route Planner"], size=48, bold=True, space=0)
text(s, 0.7, 3.55, 5.4, 1.4, ["Finding a short route for a delivery van on a real city map"], size=26, color=GREEN)
text(s, 0.7, 5.1, 5.6, 1.4, [("Shafkat Khalek Khan", 22, NAVY, True),
                             ("AI 230 Introduction to Algorithms, Fall 2026", 18, MUTED, False)], space=6)
fit_picture(s, pic_title_map(), 6.3, 0.5, 6.8, 6.6)

# 2. the problem
s = new_slide("The problem", (
    f"Here is a real example: the depot is Helsinki Central Station and there are {len(STOPS) - 1} delivery "
    "stops nearby (Ateneum, Stockmann, Esplanadi, Senate Square, Kiasma, Kluuvi, Erottaja). The van can only "
    "drive on real roads, and some of them are one-way. The question is simple to ask and hard to answer: "
    "in what order should it visit them so the total drive is as short as possible?"))
text(s, 0.6, 1.8, 5.4, 4.8, [
    "A van leaves the depot, delivers parcels, and comes back.",
    ("In what order should it visit the stops so the drive is as short as possible?", 30, GREEN, True),
], size=28, space=30)
fit_picture(s, pic_problem(), 6.2, 1.3, 6.9, 6.0)

# 3. map -> graph
s = new_slide("Step 1: turn the map into a graph", (
    f"The map is central Helsinki from OpenStreetMap. Every intersection, or point along a road, is a node: "
    f"{g.num_nodes:,} of them. Every road segment is an edge with its length in meters: {g.num_edges:,} "
    "directed edges. One-way streets only get the edge in the legal direction, so 749 segments are one-way. "
    "I stored it as an adjacency list, because each intersection only has one or two roads out of it, so a "
    "full matrix would be almost all empty. I also kept only the largest strongly connected part "
    "(Kosaraju's algorithm), so the van can get from every stop to every other stop and back. "
    "The picture is a small corner around the depot. Grey lines are two-way roads, orange arrows one-way."))
fit_picture(s, pic_graph(), 0.5, 1.45, 7.6, 5.8)
text(s, 8.4, 1.7, 4.5, 5.4, [
    ("Dot = intersection", 26, NAVY, True),
    ("Line = road between two intersections, with its length", 26, NAVY, True),
    ("Arrow = one-way street", 26, ORANGE, True),
    (f"{g.num_nodes:,} intersections in central Helsinki", 22, MUTED, False),
], space=26)

# 4. shortest path
s = new_slide("Step 2: shortest drive between two stops", (
    "Dijkstra's algorithm grows outward from the start like a ripple, always settling the closest point it "
    "has not finished yet, until it reaches the goal. With a heap it runs in O((V + E) log V), under a "
    "millisecond here. The blue dots are every point it had to settle. A* is the same idea, but it adds the "
    "straight-line distance to the goal, so it leans toward the goal. On this trip "
    f"({trip_m:,.0f} m) Dijkstra settled {counts['Dijkstra']:,} points and A* {counts['A*']:,}, with the same "
    "answer. Over 500 random trips A* settled 62% fewer points but was only about 25% faster, because each "
    "step computes a straight-line distance. For the route planner I run Dijkstra once from each stop, "
    "which gives the distance from that stop to all the others at once."))
text(s, 0.6, 1.4, W - 1.2, 0.8, [
    "Explore outward from the start, nearest first, until you reach the goal."], size=24, color=GREEN, bold=True)
fit_picture(s, search_png, 0.6, 2.1, W - 1.2, 5.25)

# 5. why the order is hard
s = new_slide("Step 3: the hard part is the order", (
    "Once we know the road distance between every pair of stops, we still have to choose the order. With n "
    "stops there are n factorial possible orders (one-way streets mean a route and its reverse are different). "
    "That is the Traveling Salesman Problem. It is NP-hard: nobody knows a method that always finds the best "
    "order quickly, and finding one would prove P = NP. I showed this with a reduction from Hamiltonian Cycle "
    "that still works for one-way, shortest-path distances. NP-hard is a worst-case statement: small cases are "
    "fine. Checking 20 stops one by one at a billion routes per second would take about 77 years."))
text(s, 0.6, 1.6, 4.6, 5.5, [
    "Every extra stop multiplies the number of possible routes.",
    ("This is the Traveling Salesman Problem: no one knows a fast way that always finds the best order.",
     22, MUTED, False),
], size=28, bold=True, space=28)
fit_picture(s, pic_explosion(), 5.3, 1.35, 7.6, 5.9)

# 6. approach
s = new_slide("My approach: make a quick guess, then fix it", (
    "Quick guess: nearest neighbor, always drive to the closest stop not visited yet. O(k^2), instant, but "
    "on average 15 to 19% too long. Fix it: 2-opt reverses a piece of the route, Or-opt moves a run of one to "
    "three stops somewhere else, and simulated annealing tries random changes and sometimes accepts a worse "
    "one so it can escape dead ends. For small jobs, up to about 15 stops, Held-Karp dynamic programming "
    "checks every order cleverly in O(k^2 2^k) and gives the true best, which I use to grade the heuristics. "
    f"On the sample stops the quick guess is {QUICK_KM:.1f} km and the fixed route {BEST_KM:.1f} km, "
    f"{SAVING:.0f}% shorter, and Held-Karp confirms it is the best possible order."))
for i, (head, body, col) in enumerate((
        ("1. Quick guess", "Always drive to the closest stop next.", ORANGE),
        ("2. Fix it", "Swap and move stops while the route gets shorter.", GREEN),
        ("3. Check it", "For small jobs, find the true best order to compare.", NAVY))):
    text(s, 0.6 + i * 4.1, 1.35, 3.9, 1.6, [(head, 26, col, True), (body, 19, NAVY, False)], space=4)
fit_picture(s, pic_before_after(), 0.6, 2.95, W - 1.2, 4.4)

# 7. live demo
s = new_slide("Live demo", (
    "Run python -m routeplanner demo in the project folder. The browser opens on the map. Press Sample stops "
    "for the landmarks, or Random, or click the map to add your own; click a stop to remove it. Press "
    "Plan route. First the orange quick guess drives along the real roads, then the green improved route "
    "draws over it, and the result line says how much shorter it is. Up to 12 stops the improved route is "
    "Held-Karp's exact answer; with more it is the best heuristic. Backup if the browser fails: "
    "python -m routeplanner plan --stops-file data/sample_stops.csv"))
text(s, 0.6, 1.7, 5.5, 5.6, [
    ("python -m routeplanner demo", 26, NAVY, True),
    "1. Click the map to add stops",
    "2. Press Plan route",
    ("3. Watch the quick guess (orange), then the fix (green)", 24, NAVY, False),
], size=24, space=22)
fit_picture(s, pic_demo(), 6.2, 1.3, 6.9, 6.0)

# 8. results
nearest_mean = gaps["nearest"][0]
s = new_slide("How good is the fixed route?", (
    f"I tested {gaps['anneal'][2]} random jobs with 6 to 13 stops and solved each one exactly with Held-Karp, "
    f"so I know the best route. On average the quick guess was {nearest_mean:.0f}% longer than the best, "
    f"2-opt {gaps['2opt'][0]:.1f}%, Or-opt {gaps['oropt'][0]:.1f}%, and simulated annealing found the best "
    f"route in {gaps['anneal'][1]} of {gaps['anneal'][2]} jobs (the one miss was 0.3% off), in about 70 ms. "
    "With 160 stops every method still finishes in under 0.2 seconds, but then there is no exact answer "
    "to compare with."))
text(s, 0.6, 1.4, W - 1.2, 0.8, [
    f"Simulated annealing found the best route in {gaps['anneal'][1]} of {gaps['anneal'][2]} tests."],
    size=24, color=GREEN, bold=True)
fit_picture(s, pic_results(gaps), 1.6, 2.2, W - 3.2, 5.1)

# 9. learned and limits
s = new_slide("What I learned, and the limits", (
    "The surprise was 2-opt, the textbook fix. It reverses part of the route, and on one-way streets that "
    "means driving those streets the other way, which forces detours. Same stops with a symmetric version "
    "of the distances: 2-opt's average gap drops from 9.1% to 0.3%. Or-opt never reverses anything, which is "
    "why it fixes most of the gap. Limits: the map is central Helsinki, not New York, because the New York "
    "map sources could not be downloaded from the environment the code was built in. Distance is used "
    "instead of travel time, there are no delivery time windows or van capacity, and above about 15 stops "
    "there is no proof the route is the best."))
for x, head, col, lines in (
        (0.6, "What I learned", GREEN, ["A quick guess is easy, but often far from the best.",
                                        "Small fixes get within about 1% of the best.",
                                        "One-way streets break the textbook fix (2-opt)."]),
        (6.9, "Limits", ORANGE, ["Map of central Helsinki, not New York.",
                                 "Shortest distance, not travel time or traffic.",
                                 "Beyond about 15 stops, no proof it is the best."])):
    box = s.shapes.add_shape(5, Inches(x), Inches(1.6), Inches(5.85), Inches(5.3))   # rounded rectangle
    box.fill.solid()
    box.fill.fore_color.rgb = rgb("#f3f5f8")
    box.line.color.rgb = rgb(col)
    box.line.width = Pt(2.5)
    text(s, x + 0.35, 1.85, 5.2, 5.0, [(head, 32, col, True)] + [(f"• {t}", 25, NAVY, False) for t in lines],
         space=22)

# 10. the three menu pieces and the three questions
s = new_slide("Three course algorithms, three answers", (
    "The three menu pieces: Dijkstra is the graph piece and it is my own code, the heap is the priority "
    "queue inside it (Python's heapq), and dynamic programming is Held-Karp, which finds the exact best "
    "order. Nearest neighbor is a greedy algorithm too. Heavy lifting: Dijkstra, because it is the only part "
    "that touches the real map; every distance and every road on the route comes from it. Ten times bigger "
    "map: on a street grid ten times bigger, one Dijkstra run took about 11 ms instead of 0.6 ms, a little more "
    "than linear, which is still instant. Ten times more stops: Held-Karp becomes impossible, so the heuristics take over; at 160 "
    "stops they still finish in 0.2 seconds. What breaks it: negative road lengths, a stop you can reach "
    "but not leave, or asking Held-Karp for more than 15 deliveries."))
for x, head, col, lines in (
        (0.6, "Menu pieces", GREEN, ["Dijkstra: the graph piece, my own code",
                                     "Heap: the priority queue inside Dijkstra",
                                     "Dynamic programming: Held-Karp, exact order",
                                     "Also greedy: nearest neighbor"]),
        (6.9, "The three questions", ORANGE, ["Heavy lifting: Dijkstra, it builds every road distance",
                                              "10x bigger map: about 11 ms per run. 10x stops: heuristics",
                                              "Breaks on: negative lengths, a one-way dead end"])):
    box = s.shapes.add_shape(5, Inches(x), Inches(1.6), Inches(5.85), Inches(5.3))   # rounded rectangle
    box.fill.solid()
    box.fill.fore_color.rgb = rgb("#f3f5f8")
    box.line.color.rgb = rgb(col)
    box.line.width = Pt(2.5)
    text(s, x + 0.35, 1.85, 5.2, 5.0, [(head, 30, col, True)] + [(f"• {t}", 22, NAVY, False) for t in lines],
         space=18)

# 11. AI use and questions
s = new_slide("Use of AI, and questions", (
    "Same disclosure as section 11 of the report. The capstone write-up wasn't on our portal, so I worked "
    "from the syllabus paragraph and went with Claude's suggestion for the project. Claude, an AI assistant "
    "made by Anthropic, wrote the code, the tests, the demo, the report and these slides. My part was the "
    "direction and the checking: a full second review, which caught two mistakes, and a Windows bug check. "
    "I'm responsible for all of it."))
text(s, 0.6, 1.7, W - 1.2, 3.2, [
    "Claude, an AI assistant made by Anthropic, wrote the code, tests, demo, report and these slides.",
    "I picked the direction and checked the work, and I'm responsible for all of it.",
], size=28, space=26)
text(s, 0.6, 4.6, W - 1.2, 1.6, ["Questions?"], size=66, bold=True, color=GREEN, align=PP_ALIGN.CENTER)

prs.save(ROOT / "docs" / "slides.pptx")
print("saved docs/slides.pptx with", len(prs.slides), "slides")
