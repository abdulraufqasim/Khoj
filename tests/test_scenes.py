"""The 3D view must show what the engine found, and nothing it should not."""

import json
from types import SimpleNamespace

import pytest

from khoj import cli
from khoj.detectors import run_detectors
from khoj.loader import load_dataset
from khoj.scenes import (build_scenes, funnel_scene, globe, linked_scene, loop_scene,
                         search_scene, spread, trail_scene)
from khoj.scoring import score_accounts, top_k
from khoj.structures.hash_table import HashTable
from khoj.structures.trie import Trie
from khoj.tracing import trace_money

TITLES = ["Payments", "Loop", "Mule account", "Linked accounts", "Blacklist", "Risk score",
          "Money trail", "Account search"]


def analysis_of(dataset, can_see=lambda account_id: True):
    """The same parts the dashboard gives to its pages."""
    detection = run_detectors(dataset)
    risks = score_accounts(detection.flags)
    risk_of, trie = HashTable(), Trie()
    for risk in risks:
        risk_of.put(risk.account_id, risk)
    for account_id in dataset.graph.vertices():
        trie.insert(account_id)
    return SimpleNamespace(dataset=dataset, detection=detection, risks=risks,
                           risk_of=risk_of, trie=trie, can_see=can_see)


@pytest.fixture(scope="module")
def analysis(tmp_path_factory):
    folder = tmp_path_factory.mktemp("data")
    cli.main(["generate", "--transactions", "5000", "--out", str(folder)])
    (folder / "ground_truth.csv").unlink()  # the 3D view must not need it
    return analysis_of(load_dataset(folder))


@pytest.fixture(scope="module")
def scenes(analysis):
    return {scene["title"]: scene for scene in build_scenes(analysis)}


def test_there_is_one_scene_for_each_part_of_khoj(scenes):
    assert list(scenes) == TITLES


def test_every_scene_can_be_drawn(scenes):
    json.dumps(list(scenes.values()))
    for scene in scenes.values():
        names = [point["name"] for point in scene["points"]]
        assert names and len(set(names)) == len(names)
        assert {point["kind"] for point in scene["points"]} <= set(scene["legend"])
        for point in scene["points"]:
            assert all(abs(point[axis]) <= 1.2 for axis in "xyz")
        for link in scene["links"]:
            assert 0 <= link["from"] < len(names) and 0 <= link["to"] < len(names)


def test_the_loop_is_the_one_the_engine_found(scenes, analysis):
    scene, cycle = scenes["Loop"], analysis.detection.cycles[0]
    assert [point["name"] for point in scene["points"]] == cycle.accounts
    assert [link["step"] for link in scene["links"]] == list(range(len(cycle.edges)))
    assert scene["links"][-1]["to"] == 0  # the money comes back to the start


def test_taller_bars_mean_higher_scores(scenes, analysis):
    points = scenes["Risk score"]["points"]
    assert [p["name"] for p in points] == [r.account_id for r in top_k(analysis.risks, 8)]
    heights = [point["y"] for point in points]
    assert heights == sorted(heights, reverse=True)


def test_each_search_step_adds_one_character(scenes):
    scene = scenes["Account search"]
    for link in scene["links"]:
        parent, child = scene["points"][link["from"]], scene["points"][link["to"]]
        assert child["name"][:-1] == parent["name"]


def test_an_employee_sees_only_payments_that_touch_their_accounts(analysis):
    mine = analysis.risks[0].account_id
    limited = SimpleNamespace(**{**vars(analysis), "can_see": lambda name: name == mine})
    scenes = {scene["title"]: scene for scene in build_scenes(limited)}
    scene = scenes["Payments"]
    for link in scene["links"]:
        ends = (scene["points"][link["from"]]["name"], scene["points"][link["to"]]["name"])
        assert mine in ends


def test_nothing_to_show_gives_no_scenes(analysis):
    empty = SimpleNamespace(
        dataset=analysis.dataset, risks=[], risk_of=HashTable(), trie=Trie(),
        can_see=lambda name: False,
        detection=SimpleNamespace(cycles=[], clusters=[], funnels=[], blacklist_flags=[]))
    assert build_scenes(empty) == []


def test_positions():
    assert spread(1, 0, 10) == [5]
    assert spread(3, 0, 10) == [0, 5, 10]
    for x, y, z in globe(20):
        assert x * x + y * y + z * z == pytest.approx(1)


def test_a_page_can_ask_for_the_item_the_user_chose(analysis):
    found = analysis.detection
    cycle, funnel, cluster = found.cycles[-1], found.funnels[-1], found.clusters[-1]
    assert loop_scene(analysis, cycle).points[0]["name"] == cycle.accounts[0]
    assert funnel_scene(analysis, funnel).points[0]["name"] == funnel.account
    assert linked_scene(analysis, cluster).points[0]["name"] == cluster.accounts[0]
    words = analysis.trie.autocomplete("ACC", 3)
    names = [point["name"] for point in search_scene(analysis, words).points]
    assert set(words) <= set(names)


@pytest.mark.parametrize("hops", [1, 6])
def test_a_trail_of_any_length_fits_the_picture(analysis, hops):
    origin = top_k(analysis.risks, 1)[0].account_id
    trail = trace_money(analysis.dataset.graph, origin, hops)
    scene = trail_scene(analysis, trail)
    assert scene.points[0]["name"] == origin
    assert all(abs(point[axis]) <= 1.2 for point in scene.points for axis in "xyz")
