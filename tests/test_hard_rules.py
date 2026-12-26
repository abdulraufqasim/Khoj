"""Checks the project's hard rules by reading the source code itself."""

import ast
from pathlib import Path

import pytest

KHOJ = Path(__file__).resolve().parent.parent / "khoj"
BANNED_MODULES = {"networkx", "igraph", "scipy", "pandas", "heapq",
                  "collections", "queue"}
BANNED_NAMES = {"dict", "set", "frozenset"}
BANNED_SYNTAX = (ast.Dict, ast.Set, ast.DictComp, ast.SetComp)

RESTRICTED_FILES = [
    *sorted((KHOJ / "structures").glob("*.py")),
    *sorted((KHOJ / "detectors").glob("*.py")),
    *sorted(KHOJ.glob("scoring.py")),
]
FILES_THAT_MAY_NAME_GROUND_TRUTH = {"config.py", "generator.py", "evaluate.py"}


def find_problems(source):
    problems = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
        else:
            modules = []
        problems += [m for m in modules if m.split(".")[0] in BANNED_MODULES]
        if isinstance(node, BANNED_SYNTAX):
            problems.append(type(node).__name__)
        if isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            problems.append(node.id)
    return problems


@pytest.mark.parametrize("path", RESTRICTED_FILES, ids=lambda p: p.name)
def test_no_banned_module_dict_or_set(path):
    assert find_problems(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("source", [
    "import heapq", "from collections import deque", "x = {}", "x = {1}",
    "x = dict()", "x = {a for a in b}",
])
def test_the_checker_itself_catches_violations(source):
    assert find_problems(source)


def test_only_allowed_files_mention_the_ground_truth_file():
    for path in KHOJ.rglob("*.py"):
        if path.name not in FILES_THAT_MAY_NAME_GROUND_TRUTH:
            source = path.read_text(encoding="utf-8")
            assert "ground_truth.csv" not in source, path
            assert "GROUND_TRUTH_FILE" not in source, path
