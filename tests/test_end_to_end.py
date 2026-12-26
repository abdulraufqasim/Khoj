"""Runs the real commands on a small dataset, plus the evaluation arithmetic."""

import pytest

from khoj import cli
from khoj.evaluate import Score, load_ground_truth
from khoj.report import DISCLAIMER


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory):
    folder = tmp_path_factory.mktemp("data")
    assert cli.main(["generate", "--transactions", "2000", "--seed", "42",
                     "--out", str(folder)]) == 0
    return folder


def run(capsys, *arguments):
    code = cli.main([str(argument) for argument in arguments])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_analyze(data_dir, capsys):
    code, out, _ = run(capsys, "analyze", "--data", data_dir, "--top", 5)
    assert code == 0
    assert "Top 5 of" in out
    assert "  5. ACC" in out and "  6. ACC" not in out
    assert out.rstrip().endswith(DISCLAIMER)
    assert out.isascii()  # safe in a plain Windows terminal
    assert max(len(line) for line in out.splitlines()) <= 79


def test_analyze_is_deterministic(data_dir, capsys):
    first = run(capsys, "analyze", "--data", data_dir)
    assert first == run(capsys, "analyze", "--data", data_dir)


def test_analyze_does_not_need_the_ground_truth(tmp_path, capsys):
    run(capsys, "generate", "--transactions", 1000, "--out", tmp_path)
    (tmp_path / "ground_truth.csv").unlink()
    assert run(capsys, "analyze", "--data", tmp_path)[0] == 0
    code, _, err = run(capsys, "evaluate", "--data", tmp_path)
    assert code == 1 and "File not found" in err


def test_trace(data_dir, capsys):
    code, out, _ = run(capsys, "trace", "--data", data_dir, "--account", "ACC000001",
                       "--hops", 2)
    assert code == 0
    assert "MONEY TRAIL from ACC000001" in out
    assert out.isascii()


def test_search(data_dir, capsys):
    code, out, _ = run(capsys, "search", "--data", data_dir, "--bank", "HBL",
                       "--prefix", "ACC0001", "--limit", 3)
    assert code == 0
    assert out.split("\n")[1:4] == ["  ACC000105", "  ACC000113", "  ACC000121"]
    assert "more exist" in out
    assert "No account ID" in run(capsys, "search", "--data", data_dir, "--bank", "HBL",
                                 "--prefix", "XYZ")[1]


def test_evaluate(data_dir, capsys):
    code, out, _ = run(capsys, "evaluate", "--data", data_dir)
    assert code == 0
    for name in ("circular_loop", "shared_identity", "rapid_funnel", "overall"):
        assert name in out


@pytest.mark.parametrize("arguments, message", [
    (("analyze", "--data", "no_such_folder"), "File not found"),
    (("trace", "--account", "NOBODY"), "Unknown account: NOBODY"),
    (("trace", "--account", "ACC000001", "--since", "monday"), "--since must look like"),
])
def test_errors_are_messages_not_tracebacks(data_dir, capsys, arguments, message):
    if "--data" not in arguments:
        arguments += ("--data", data_dir)
    code, _, err = run(capsys, *arguments)
    assert code == 1
    assert message in err


@pytest.mark.parametrize("arguments", [
    ["analyze", "--top", "0"], ["analyze", "--top", "ten"],
    ["trace", "--account", "ACC000001", "--hops", "-1"], [],
])
def test_bad_options_are_refused(arguments, capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(arguments)
    assert stop.value.code == 2


def test_score_arithmetic():
    score = Score("x", flagged={"A", "B", "C", "D"}, planted={"A", "B", "E"})
    assert score.precision() == 2 / 4
    assert score.recall() == 2 / 3
    assert score.f1() == pytest.approx(4 / 7)
    empty = Score("x", set(), set())
    assert (empty.precision(), empty.recall(), empty.f1()) == (0, 0, 0)


def test_only_mules_are_scored_in_a_funnel(tmp_path):
    (tmp_path / "ground_truth.csv").write_text(
        "pattern_id,pattern_type,account_id,role\n"
        "FUNNEL001,rapid_funnel,M,mule\n"
        "FUNNEL001,rapid_funnel,S,sender\n"
        "FUNNEL001,rapid_funnel,C,cash_out\n", encoding="utf-8")
    planted, _ = load_ground_truth(tmp_path)
    assert planted["rapid_funnel"] == {"M"}
