"""Build docs/slides.pptx from the benchmark plots. Run after bench/run_benchmarks.py.

    python docs/make_slides.py
"""

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
DARK = RGBColor(0x1F, 0x2A, 0x44)
ACCENT = RGBColor(0x1F, 0x77, 0xB4)
GREY = RGBColor(0x55, 0x55, 0x55)

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


def text_box(slide, x, y, w, h, lines, size=20, color=DARK, bold_first=False):
    tf = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.font.size = Pt(size)
        p.font.color.rgb = color
        p.font.bold = bold_first and i == 0
        p.space_after = Pt(10)
    return tf


def slide(title, bullets=(), image=None, notes="", img_w=6.6, bullet_w=None, size=22):
    s = prs.slides.add_slide(BLANK)
    bar = s.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(0.12))
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT
    bar.line.fill.background()
    text_box(s, 0.6, 0.35, 12, 1, [title], size=34, bold_first=True)
    if image:
        # leave a 0.3 inch gap between the text and the picture
        bw = min(bullet_w or 5.8, 13.333 - img_w - 0.4 - 0.6 - 0.3)
        text_box(s, 0.6, 1.5, bw, 5.5, [f"• {b}" for b in bullets], size=size)
        s.shapes.add_picture(str(image), Inches(13.333 - img_w - 0.4), Inches(1.4), width=Inches(img_w))
    else:
        text_box(s, 0.6, 1.5, bullet_w or 12, 5.5, [f"• {b}" for b in bullets], size=size)
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def table(s, x, y, w, rows, col_w=None, size=16):
    shape = s.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(0.45 * len(rows)))
    t = shape.table
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = t.cell(r, c)
            cell.text = str(val)
            for p in cell.text_frame.paragraphs:
                p.font.size = Pt(size)
                p.font.bold = r == 0
    if col_w:
        for c, cw in enumerate(col_w):
            t.columns[c].width = Inches(cw)


# 1 title
s = prs.slides.add_slide(BLANK)
text_box(s, 0.8, 2.2, 11.5, 1.2, ["Delivery Route Planner"], size=48, bold_first=True)
text_box(s, 0.8, 3.4, 11.5, 1, ["Shortest paths + an NP-hard stop order on a real road map"], size=26, color=ACCENT)
text_box(s, 0.8, 4.8, 11.5, 1.5, ["Shafkat Khalek Khan", "AI 230 Introduction to Algorithms, Project 4 Capstone, Fall 2026"],
         size=20, color=GREY)
s.notes_slide.notes_text_frame.text = (
    "Hi, I'm Shafkat. My capstone is a delivery route planner: a courier leaves a depot, drops parcels at "
    "several addresses and comes back. It runs on a real street map and combines shortest paths with the "
    "Traveling Salesman Problem.")

# 2 problem
slide("The problem splits in two", [
    "Input: a road map, a depot, and k delivery stops",
    "Output: a drivable route that visits every stop and returns",
    "Part 1, road distance between two stops: shortest paths, polynomial (Dijkstra)",
    "Part 2, the order of the stops: Traveling Salesman Problem, NP-hard",
    "Pipeline: snap stops to roads → k Dijkstra runs → k × k distance matrix → order stops → stitch the route",
], notes="The key design idea is the split. Only step 2 touches the big graph, and it's polynomial. The hard "
         "step only ever sees a small k by k matrix, so map size and number of stops are separate concerns.")

# 3 map
slide("The road graph: central Helsinki, OpenStreetMap", [
    "1,288 nodes, 1,949 directed road segments",
    "749 segments are one-way: the matrix is asymmetric",
    "Adjacency list, O(V + E) memory; E ≈ 1.5 V, so a matrix would be wasted",
    "Kept the largest strongly connected component (Kosaraju) so every stop can be reached and left",
    "Edge weight = segment length in meters",
], image=RES / "demo_route_heldkarp.png", img_w=5.0, bullet_w=7.2,
    notes="Data comes from the OpenStreetMap extract that ships with the pyrosm library. I kept only drivable "
          "roads, made one-way streets single directed edges, and used Kosaraju's SCC algorithm to drop 154 "
          "dead-end nodes you could drive into but not out of.")

# 4 shortest paths
s = slide("Shortest paths: Dijkstra vs A*", [
    "Dijkstra with a binary heap, O((V + E) log V); stops early once all target stops are settled",
    "A*: priority = distance so far + straight line to target; never overestimates, so still exact",
    "A* settles 62% fewer nodes but is only 25% faster: each step computes a haversine (trig)",
    "Bellman-Ford 16× slower; Floyd-Warshall 3.4 s vs 0.55 s for V Dijkstra runs on the full map",
], image=RES / "e1_dijkstra_vs_astar.png", img_w=6.0, bullet_w=6.4, size=20,
    notes="500 random trips, both always agree. The operation count drops a lot more than the time does: that's "
          "the model-versus-machine gap from Project 1. For the distance matrix I use Dijkstra, not A*, because one "
          "Dijkstra run gives distances to all the other stops at once.")

# 5 NP-hard
slide("Why ordering the stops is NP-hard", [
    "TSP decision version: is there a tour of length ≤ L? In NP: check a tour in O(k)",
    "Reduction from Hamiltonian Cycle: same vertices, D[i][j] = 1 if edge i → j exists, else 2",
    "Hamiltonian cycle exists ⇔ a tour of length ≤ n exists (only weight-1 edges fit)",
    "Works for directed graphs, and 1 and 2 satisfy the triangle inequality",
    "So it stays NP-hard for asymmetric shortest-path distances like mine",
], notes="A polynomial TSP algorithm would solve Hamiltonian Cycle in polynomial time, so P would equal NP. The two "
         "details matter: my matrix is asymmetric because of one-way streets, and it obeys the triangle inequality "
         "because every entry is itself a shortest path. The reduction covers both. NP-hard is a worst-case statement: "
         "it doesn't mean every Helsinki instance is hard, and small ones clearly aren't.")

# 6 exact
slide("Exact baseline: Held-Karp dynamic programming", [
    "best[S][j] = shortest path from depot through set S ending at j",
    "best[S][j] = min over i of best[S − {j}][i] + D[i][j]",
    "O(k² 2^k) time, O(k 2^k) memory; subsets as bitmasks",
    "15 stops: 0.14 s. Brute force (k − 1)! at 10 stops: 0.21 s",
    "Used as ground truth to measure the heuristics",
], image=RES / "e4_runtime.png", img_w=6.6, bullet_w=5.4, size=20,
    notes="Still exponential, but at 13 stops the inner loop runs about 590,000 times instead of checking 479 million tours. "
          "Extending the trend, 25 stops would need hundreds of millions of table entries.")

# 7 heuristics
slide("Heuristics for any number of stops", [
    "Nearest neighbor, O(k²): always drive to the closest unvisited stop (greedy)",
    "2-opt: reverse a segment if it shortens the tour; priced in O(1) with forward and backward prefix sums",
    "Or-opt: move a run of 1 to 3 stops elsewhere, keeping its direction",
    "Simulated annealing: random 2-opt / Or-opt moves; accept worse moves with probability e^(−Δ/T); seeded",
], notes="The asymmetric twist: reversing a segment means driving it backwards, which costs something different on "
         "one-way streets. Two prefix-sum arrays, forwards and backwards, let me price any reversal with a "
         "subtraction, so each move is still O(1).")

# 8 results
slide("How close to optimal? 320 instances, 6 to 13 stops", [
    "Nearest neighbor: 15 to 19% above optimal on average",
    "NN + 2-opt: 5 to 10%",
    "NN + 2-opt + Or-opt: under 3%",
    "Simulated annealing: optimal on 319 of 320, about 70 ms",
    "160 stops: every heuristic under 0.2 s",
], image=RES / "e3_optimality_gap.png", img_w=6.4, bullet_w=5.6,
    notes="Each point is the mean over 40 random instances, solved exactly with Held-Karp. The one annealing miss "
          "was 0.3% off.")

# 9 surprise
s = slide("The surprise: one-way streets break 2-opt", [
    "Same 40 sets of 10 stops, two matrices: real, and symmetrized (average of both directions)",
    "Reversing a segment on one-way streets forces a detour around the block",
    "Or-opt never reverses, which is why it fixes most of the gap",
], bullet_w=12, size=22,
    notes="This was my hypothesis for why the textbook method was underperforming, so I tested it directly: same stops, "
          "same algorithm, only the matrix changes. The average gap goes from 9.1% to 0.3%.")
table(s, 1.5, 4.3, 10, [["matrix", "mean gap", "worst gap", "optimal"],
                        ["real (one-way streets)", "9.1%", "34.0%", "14 of 40"],
                        ["symmetrized", "0.3%", "5.7%", "35 of 40"]], size=20)

# 10 demo
slide("Live demo", [
    "python -m routeplanner info",
    "python -m routeplanner path --seed 1",
    "python -m routeplanner plan --deliveries 12 --seed 5",
    "python -m routeplanner plan --deliveries 40 --map route.png",
    "python -m routeplanner plan --stops-file data/sample_stops.csv",
    "python -m pytest -q   (97 tests)",
], size=24, notes="Seed 5 with 12 deliveries is a good example: nearest neighbor and 2-opt are both 10% above optimal, "
                  "Or-opt is 2.4% above, and annealing matches Held-Karp exactly.")

# 11 limits
slide("Where it fails, and what I'd do next", [
    "Greedy zig-zags when stops sit on both sides of the depot (worst case 68% above optimal)",
    "Local search gets stuck: worst Or-opt case 21% above optimal",
    "Annealing has no guarantee; above 15 stops I can't check it against the true optimum",
    "No proven-bound approximation: Christofides and the MST 2-approximation need a symmetric matrix",
    "Next: travel time instead of distance, time windows, van capacity, a bigger map",
], size=21, notes="I chose measured heuristics over a symmetric approximation algorithm because symmetrizing would plan "
                  "routes that go the wrong way down one-way streets.")

prs.save(ROOT / "docs" / "slides.pptx")
print("saved docs/slides.pptx with", len(prs.slides), "slides")
