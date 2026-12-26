"""Draws the benchmark charts. The only module that needs matplotlib."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # write files without opening a window
import matplotlib.pyplot as plt

from benchmarks.runner import QUERIES, TIME_LIMIT, TOP_K

BLUE, ORANGE = "#257de0", "#f47230"
TEXT, MUTED, GRID = "#191919", "#666666", "#e3e3e3"

# benchmark -> (file name, title, name of our version, name of the naive one)
CHARTS = {
    "hash_table": ("hash_table.png", f"{QUERIES:,} account lookups",
                   "HashTable", "Linear scan"),
    "union_find": ("union_find.png", "Grouping accounts by shared device or SIM",
                   "Union-Find", "Every pair"),
    "deque": ("deque.png", "Finding rapid funnels", "Deque window", "Full rescan"),
    "min_heap": ("min_heap.png", f"Choosing the top {TOP_K} accounts",
                 "MinHeap", "Repeated maximum"),
    "trie": ("trie.png", f"{QUERIES:,} prefix searches", "Trie", "Scan every ID"),
}


def draw_plots(timings, out_dir):
    """Save one PNG per comparison, plus one for the whole analysis."""
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    for name, (file_name, title, our_name, naive_name) in CHARTS.items():
        _draw_comparison(timings, name, folder / file_name, title, our_name, naive_name)
    _draw_busy_account(timings, folder / "busy_account.png")
    _draw_pipeline(timings, folder / "pipeline.png")


def _new_chart(title, x_label, y_label):
    figure, axes = plt.subplots(figsize=(8, 4.8), dpi=150)
    axes.set_title(title, loc="left", fontsize=13, fontweight="bold", color=TEXT, pad=14)
    axes.set_xlabel(x_label, color=MUTED)
    axes.set_ylabel(y_label, color=MUTED)
    axes.tick_params(colors=MUTED, which="both", length=0)
    axes.grid(True, which="major", color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(GRID)
    return figure, axes


def _draw_line(axes, points, name, color):
    x = [_x_value(point) for point in points]
    y = [point.seconds for point in points]
    axes.plot(x, y, color=color, linewidth=2, marker="o", markersize=8,
              markeredgecolor="white", markeredgewidth=1.5, label=name)
    axes.annotate(f"{name}\n{_readable(y[-1])}", (x[-1], y[-1]), xytext=(10, 0),
                  textcoords="offset points", va="center", fontsize=9, color=TEXT)


def _draw_busy_account(timings, path):
    _draw_comparison(timings, "busy_account", path,
                     "Rapid funnel check on one busy account", "Deque window",
                     "Full rescan", "Payments received by the account (log scale)")


def _x_value(point):
    return point.items if point.benchmark == "busy_account" else point.transactions


def _draw_comparison(timings, benchmark, path, title, our_name, naive_name,
                     x_label="Transactions in the dataset (log scale)"):
    figure, axes = _new_chart(title, x_label, "Median time in seconds (log scale)")
    axes.set_xscale("log")
    axes.set_yscale("log")
    for version, name, color in (("khoj", our_name, BLUE), ("naive", naive_name, ORANGE)):
        points = [t for t in timings
                  if t.benchmark == benchmark and t.version == version]
        _draw_line(axes, points, name, color)
        if points[-1].stopped:
            axes.annotate(f"stopped: over {TIME_LIMIT}s",
                          (_x_value(points[-1]), points[-1].seconds),
                          xytext=(0, 12), textcoords="offset points", ha="center",
                          fontsize=9, color=TEXT)
    _label_sizes(axes, [t for t in timings if t.benchmark == benchmark])
    axes.legend(frameon=False, loc="upper left", labelcolor=TEXT)
    _finish(figure, axes, path)


def _draw_pipeline(timings, path):
    """Total time of all `analyze` stages. Linear axes: a straight line = O(n)."""
    figure, axes = _new_chart("Full analysis: load, detect, score and rank",
                              "Transactions in the dataset", "Total of median stage times (s)")
    totals = {}
    for t in timings:
        if t.benchmark.startswith("pipeline: "):
            totals[t.transactions] = totals.get(t.transactions, 0) + t.seconds
    x, y = list(totals), list(totals.values())
    axes.plot(x, y, color=BLUE, linewidth=2, marker="o", markersize=8,
              markeredgecolor="white", markeredgewidth=1.5)
    axes.annotate(_readable(y[-1]), (x[-1], y[-1]), xytext=(10, 0),
                  textcoords="offset points", va="center", fontsize=9, color=TEXT)
    axes.set_ylim(bottom=0)
    axes.xaxis.set_major_formatter(lambda value, _: f"{value:,.0f}")
    _finish(figure, axes, path)


def _label_sizes(axes, timings):
    sizes = sorted({_x_value(t) for t in timings})
    axes.set_xticks(sizes, [f"{size:,}" for size in sizes])
    axes.minorticks_off()


def _finish(figure, axes, path):
    figure.subplots_adjust(left=0.11, right=0.83, top=0.88, bottom=0.13)
    figure.savefig(path)
    plt.close(figure)


def _readable(seconds):
    if seconds >= 1:
        return f"{seconds:.1f} s"
    if seconds >= 0.001:
        return f"{seconds * 1000:.1f} ms"
    return f"{seconds * 1_000_000:.0f} µs"
