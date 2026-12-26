"""The benchmark is only fair if both versions give the same answer."""

import csv

import pytest

from benchmarks import naive, runner


def test_small_benchmark_runs_and_saves_timings(tmp_path):
    # run_benchmarks raises RuntimeError if any pair of answers differs.
    timings = runner.run_benchmarks(tmp_path, sizes=(1000,), runs=1, busy_sizes=(50,))
    with open(tmp_path / "timings.csv", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == len(timings)
    compared = {row["benchmark"] for row in rows if row["version"] == "naive"}
    assert compared == {"hash_table", "union_find", "deque", "min_heap", "trie",
                        "busy_account"}


def test_a_wrong_answer_stops_the_benchmark(tmp_path, monkeypatch):
    monkeypatch.setattr(naive, "prefix_scan", lambda *arguments: ["wrong"])
    with pytest.raises(RuntimeError, match="trie"):
        runner.run_benchmarks(tmp_path, sizes=(1000,), runs=1, busy_sizes=(50,))


def test_slow_naive_version_is_stopped_and_not_run_again(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "TIME_LIMIT", 0)  # everything is "too slow"
    timings = runner.run_benchmarks(tmp_path, sizes=(1000, 2000), runs=3,
                                    busy_sizes=(50, 100))
    for name in ("hash_table", "union_find", "deque", "min_heap", "trie"):
        points = [t for t in timings if t.benchmark == name and t.version == "naive"]
        assert [(t.transactions, t.stopped, len(t.runs)) for t in points] == [(1000, True, 1)]


def test_plots_are_written(tmp_path):
    plots = pytest.importorskip("benchmarks.plots")
    timings = runner.run_benchmarks(tmp_path, sizes=(1000,), runs=1, busy_sizes=(50,))
    plots.draw_plots(timings, tmp_path)
    assert len(list(tmp_path.glob("*.png"))) == 7
