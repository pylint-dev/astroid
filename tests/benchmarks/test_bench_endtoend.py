# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""End-to-end benchmarks running astroid over real projects the way pylint
does: parse, walk every node, and ``safe_infer`` the ones that matter
(``Call``, ``Attribute``, ``Name``), plus a cold-start subprocess lint to
catch import-time regressions the in-process benches cannot see, a
numpy-style module for the numpy brains, and two pathological modules inferred
without the inference budget: a deep recursion through a class hierarchy, and
an attribute computed from itself.

Projects and their pinned SHAs mirror pylint's primer corpus:
https://github.com/pylint-dev/pylint/blob/main/tests/primer/packages_to_prime.json
"""

# Fixture-name / argument-name match is the standard pytest idiom.
# pylint: disable=redefined-outer-name

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pytest

from astroid import helpers, manager, nodes
from astroid.context import InferenceContext

if TYPE_CHECKING:
    from pytest_codspeed import BenchmarkFixture


class _Project(NamedTuple):
    url: str
    sha: str
    subdirs: tuple[tuple[str, ...], ...]


# Mirrors tests/primer/packages_to_prime.json in pylint.
_PROJECTS: dict[str, _Project] = {
    "flask": _Project(
        url="https://github.com/pallets/flask",
        sha="4cae5d8e411b1e69949d8fae669afeacbd3e5908",
        subdirs=(("src", "flask"),),
    ),
    "black": _Project(
        url="https://github.com/psf/black",
        sha="acc73dc4ff97d2c1d5999914a9a182b6e2728b8a",
        subdirs=(("src", "black"), ("src", "blackd"), ("src", "blib2to3")),
    ),
}

_INFERABLE = (nodes.Call, nodes.Attribute, nodes.Name)


def _clone_primer_project(
    name: str, tmp_path_factory: pytest.TempPathFactory
) -> list[Path]:
    """Sparse-clone a primer project at its pinned SHA, return its ``.py`` files.

    ``--filter=blob:none`` skips fetching file contents until they are
    needed; ``sparse-checkout`` restricts that fetch to the project's
    declared source subdirs (essential for huge repos like pandas).
    """
    project = _PROJECTS[name]
    clone_root = tmp_path_factory.mktemp(f"{name}-bench")
    subprocess.run(
        [
            "git",
            "clone",
            "--no-checkout",
            "--filter=blob:none",
            "--no-tags",
            "--single-branch",
            project.url,
            str(clone_root),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "git",
            "-C",
            str(clone_root),
            "sparse-checkout",
            "set",
            *("/".join(parts) for parts in project.subdirs),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(clone_root), "checkout", project.sha],
        check=True,
        capture_output=True,
    )
    files: list[Path] = []
    for subdir in project.subdirs:
        files.extend(clone_root.joinpath(*subdir).rglob("*.py"))
    return sorted(files)


@pytest.fixture(scope="session")
def flask_files(tmp_path_factory: pytest.TempPathFactory) -> list[Path]:
    return _clone_primer_project("flask", tmp_path_factory)


@pytest.fixture(scope="session")
def black_files(tmp_path_factory: pytest.TempPathFactory) -> list[Path]:
    return _clone_primer_project("black", tmp_path_factory)


def _parse_all(files: list[Path], mgr: manager.AstroidManager) -> int:
    """Cold-cache parse of every file (rebuilder hot path)."""
    mgr.clear_cache()
    for f in files:
        mgr.ast_from_file(str(f))
    return len(files)


def _walk_and_infer(files: list[Path], mgr: manager.AstroidManager) -> int:
    """Pylint-shaped traversal: parse, walk, safe_infer call sites."""
    mgr.clear_cache()
    count = 0
    for f in files:
        mod = mgr.ast_from_file(str(f))
        for node in mod.nodes_of_class(nodes.NodeNG):
            if isinstance(node, _INFERABLE):
                helpers.safe_infer(node)
                count += 1
    return count


_MINIMAL_LINT_TARGET = '''\
"""Minimal module for the cold-start benchmark.

Intentionally tiny but exercises brain_builtin_inference (always-on,
loaded by both the eager and lazy registration paths) without
triggering any optional brain plugin: no stdlib imports, no
dataclasses, no typing, no enum. That keeps cold-start cost dominated
by Python + pylint + astroid startup, which is the point.
"""


def add(a, b):
    return a + b


result = add(len("ab"), 2)
'''


@pytest.fixture(scope="session")
def minimal_module(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Tiny Python file used as the lint target for cold-start runs."""
    path = tmp_path_factory.mktemp("lint-target") / "minimal.py"
    path.write_text(_MINIMAL_LINT_TARGET, encoding="utf-8")
    return path


def _pylint_one_file(target: Path) -> None:
    """Run ``python -m pylint <target>`` in a fresh subprocess.

    pylint exits non-zero whenever it emits any message (warnings,
    refactor hints, etc.), which is expected on most files. We don't
    care about the exit code here, only the wall time.
    """
    subprocess.run(
        [sys.executable, "-m", "pylint", str(target)],
        check=False,
        capture_output=True,
    )


_NUMPY_MODULE_HEADER = '''\
"""Numpy-style module for the numpy brains benchmark.

An ``ndarray`` subclass and functions chaining array methods, like the
scientific code that made the ``ndarray`` brain rebuild its class on each
inference. numpy does not need to be installed: the brains recognize
``numpy.ndarray`` and the numpy functions by their names.
"""

import numpy as np


class Basket(np.ndarray):
    def __array_finalize__(self, obj):
        super().__array_finalize__(obj)
        self.fruit = getattr(obj, "fruit", "apple")

    def total(self):
        return self.sum() + self.mean()

    def scaled(self, factor):
        return (self * factor).T

    def flat_copy(self):
        return self.copy().flatten()
'''

_NUMPY_FUNCTION_TEMPLATE = """

def pick_{index}(size):
    a = np.array([[1.0, 2.0], [3.0, 4.0]]) * size
    b = np.zeros((2, 2)) + np.ones((2, 2))
    c = {operation}
    d = c.astype(float).transpose().copy()
    basket = a.view(Basket)
    return d, basket.scaled(2).flat_copy(), isinstance(c, np.ndarray)
"""

_NUMPY_OPERATIONS = (
    "a + b",
    "a * b",
    "a - b.T",
    "(a @ b).sum(axis=0)",
    "a.reshape(2, -1).max()",
    "np.ndarray((2, 2)).dot(a)",
    "a.view(Basket).total()",
    "abs(a).clip(0, 1)",
)


@pytest.fixture(scope="session")
def numpy_module(tmp_path_factory: pytest.TempPathFactory) -> list[Path]:
    """Numpy-style module whose arrays the numpy brains infer."""
    path = tmp_path_factory.mktemp("numpy-bench") / "numpy_module.py"
    functions = (
        _NUMPY_FUNCTION_TEMPLATE.format(
            index=index, operation=_NUMPY_OPERATIONS[index % len(_NUMPY_OPERATIONS)]
        )
        for index in range(30)
    )
    path.write_text(_NUMPY_MODULE_HEADER + "".join(functions), encoding="utf-8")
    return [path]


_DEEP_RECURSION_DEPTH = 200

_DEEP_RECURSION_LEVEL_TEMPLATE = """

class Level{index}(Level{parent}):
    pass
"""

_DEEP_RECURSION_MODULE_TEMPLATE = '''\
"""Class hierarchy for the pathologically deep recursion benchmark.

A chain of {depth} classes under a diamond, and a property whose value is
found by looking attributes up through all of them. It is the reproducer of
https://github.com/pylint-dev/astroid/issues/3535: each lookup infers the
bases of every class again.
"""


class Level0:
    pass
{levels}

class Verify:
    pass


class Valid(Level{depth}, Verify):
    pass


class Image(Valid):
    @property
    def data(self):
        return self.read()

    def read(self):
        return Record()


class Table(Valid):
    def read(self):
        return Record()


class Array:
    def view(self):
        return self


class Record(Array):
    pass


class Groups(Image, Table):
    @property
    def data(self):
        data = self.read()
        data.columns = self.columns
        return data

    def check(self):
        return self.data.view()
'''


@pytest.fixture(scope="session")
def pathologically_deep_recursion_module(
    tmp_path_factory: pytest.TempPathFactory,
) -> list[Path]:
    """Module whose attribute lookups recurse through a deep class hierarchy."""
    path = tmp_path_factory.mktemp("deep-recursion-bench") / "deep_recursion_module.py"
    levels = "".join(
        _DEEP_RECURSION_LEVEL_TEMPLATE.format(index=index, parent=index - 1)
        for index in range(1, _DEEP_RECURSION_DEPTH + 1)
    )
    path.write_text(
        _DEEP_RECURSION_MODULE_TEMPLATE.format(
            depth=_DEEP_RECURSION_DEPTH, levels=levels
        ),
        encoding="utf-8",
    )
    return [path]


_CYCLIC_DATA_FLOW_METHODS = 5

_CYCLIC_DATA_FLOW_METHOD_TEMPLATE = """
    def rescale_{index}(self):
        low = self.data.min()
        high = self.data.max()
        zero = (high + low) / 2
        factor = (high - low) / {divisor}
        self.data = self.data - zero
        self.data = self.data / factor
"""

_CYCLIC_DATA_FLOW_MODULE_TEMPLATE = '''\
"""Attribute computed from itself, for the cyclic data flow benchmark.

``data`` is assigned in {methods} methods, each time from operands that are
themselves computed from ``data``. It is the second case of
https://github.com/pylint-dev/astroid/issues/3535, found in
``astropy.io.fits``: inferring ``data`` follows every path through these
assignments, and their number is multiplied by four with each method.
"""


class Image:
    def __init__(self, data):
        self.data = data
{rescale_methods}
    def has_data(self):
        return self.data is not None

    def checksum(self):
        if self.has_data():
            return self.data.sum() + self.data.size
        return 0
'''


@pytest.fixture(scope="session")
def cyclic_data_flow_module(tmp_path_factory: pytest.TempPathFactory) -> list[Path]:
    """Module whose attribute is assigned from values computed from itself."""
    path = tmp_path_factory.mktemp("cyclic-data-flow-bench") / "cyclic_data_flow.py"
    rescale_methods = "".join(
        _CYCLIC_DATA_FLOW_METHOD_TEMPLATE.format(index=index, divisor=index + 2)
        for index in range(_CYCLIC_DATA_FLOW_METHODS)
    )
    path.write_text(
        _CYCLIC_DATA_FLOW_MODULE_TEMPLATE.format(
            methods=_CYCLIC_DATA_FLOW_METHODS, rescale_methods=rescale_methods
        ),
        encoding="utf-8",
    )
    return [path]


@pytest.fixture
def no_inference_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let each inference run to its end.

    With the default budget an inference that costs too much is cut short and
    gives ``Uninferable``: the benchmark would then measure where the cut
    falls, not the work a complete answer takes.
    """
    monkeypatch.setattr(InferenceContext, "max_inferred", sys.maxsize)


def test_bench_endtoend_cold_lint(
    benchmark: BenchmarkFixture, minimal_module: Path
) -> None:
    benchmark(_pylint_one_file, minimal_module)


def test_bench_endtoend_parse_flask(
    benchmark: BenchmarkFixture, flask_files: list[Path]
) -> None:
    assert flask_files, "Expected at least one .py file in flask"
    mgr = manager.AstroidManager()
    benchmark(_parse_all, flask_files, mgr)


def test_bench_endtoend_walk_infer_flask(
    benchmark: BenchmarkFixture, flask_files: list[Path]
) -> None:
    assert flask_files, "Expected at least one .py file in flask"
    mgr = manager.AstroidManager()
    benchmark(_walk_and_infer, flask_files, mgr)


def test_bench_endtoend_walk_infer_black(
    benchmark: BenchmarkFixture, black_files: list[Path]
) -> None:
    assert black_files, "Expected at least one .py file in black"
    mgr = manager.AstroidManager()
    benchmark(_walk_and_infer, black_files, mgr)


def test_bench_endtoend_walk_infer_numpy(
    benchmark: BenchmarkFixture, numpy_module: list[Path]
) -> None:
    mgr = manager.AstroidManager()
    benchmark(_walk_and_infer, numpy_module, mgr)


@pytest.mark.usefixtures("no_inference_budget")
def test_bench_endtoend_pathologically_deep_recursion(
    benchmark: BenchmarkFixture, pathologically_deep_recursion_module: list[Path]
) -> None:
    mgr = manager.AstroidManager()
    benchmark(_walk_and_infer, pathologically_deep_recursion_module, mgr)


@pytest.mark.usefixtures("no_inference_budget")
def test_bench_endtoend_cyclic_data_flow(
    benchmark: BenchmarkFixture, cyclic_data_flow_module: list[Path]
) -> None:
    mgr = manager.AstroidManager()
    benchmark(_walk_and_infer, cyclic_data_flow_module, mgr)
