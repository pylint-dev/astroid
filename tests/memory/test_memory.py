# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Peak memory of inference on real code, checked with ``pytest --memray``.

A cache that keeps trees alive grows with the amount of code inferred, so it
can pass every unit test and still exhaust the memory of a large lint job.
That happened in astroid 4.4.0: a module-level cache keyed by statements kept
the trees the numpy brain rebuilds on each inference alive, and linting
astropy's ``test_quantity.py`` went from 250 MB to 2 GB.

Most of the peak is the modules astroid caches on purpose, so a peak limit
only catches a leak that grows past them. A smaller leak is caught by counting
the trees still alive after inference that are not cached modules: brains build
such trees on each inference, and a cache keyed by nodes keeps them alive.

The limits are a little above the measured values. Raise one only after
checking that the extra memory or trees are expected, not kept alive by a cache.
"""

from __future__ import annotations

import gc
import importlib.util
import weakref
from pathlib import Path

import pytest

from astroid import helpers, manager, nodes


def _installed_file(package: str, relative_path: str) -> Path:
    """Return the path of a file of an installed package, without importing it."""
    spec = importlib.util.find_spec(package)
    if spec is None or spec.origin is None:
        pytest.skip(f"{package} is not installed")
    return Path(spec.origin).parent / relative_path


def _infer_class(
    path: Path, class_name: str, mgr: manager.AstroidManager | None = None
) -> int:
    """Infer every call, attribute and name in one class of a module, as pylint
    does, from an empty cache.
    """
    mgr = mgr or manager.AstroidManager()
    mgr.clear_cache()
    module = mgr.ast_from_file(str(path))
    (class_def,) = (
        node
        for node in module.body
        if isinstance(node, nodes.ClassDef) and node.name == class_name
    )
    count = 0
    for node in class_def.nodes_of_class((nodes.Call, nodes.Attribute, nodes.Name)):
        helpers.safe_infer(node)
        count += 1
    return count


@pytest.mark.limit_memory("130 MB")
def test_memory_astropy_quantity_operations() -> None:
    """``Quantity`` subclasses ``ndarray``: inferring its operations goes through
    the numpy brain for most nodes.
    """
    path = _installed_file("astropy", "units/tests/test_quantity.py")
    assert _infer_class(path, "TestQuantityOperations") > 0


def _uncached_trees(mgr: manager.AstroidManager) -> list[nodes.Module]:
    """Return the live trees that are not modules in the manager's cache."""
    gc.collect()
    cached = {id(module) for module in mgr.astroid_cache.values()}
    return [
        obj
        for obj in gc.get_objects()
        if isinstance(obj, nodes.Module) and id(obj) not in cached
    ]


def test_trees_kept_alive_astropy_quantity_operations() -> None:
    """The brains build hundreds of trees while inferring this class, and 81 of
    them stay alive in astroid's caches. A cache keyed by nodes that keeps the
    others alive raises that number, however little memory they take.
    """
    path = _installed_file("astropy", "units/tests/test_quantity.py")
    mgr = manager.AstroidManager()
    mgr.clear_cache()
    before = weakref.WeakSet(_uncached_trees(mgr))
    _infer_class(path, "TestQuantityOperations", mgr)
    kept = sum(1 for tree in _uncached_trees(mgr) if tree not in before)
    assert kept <= 84, f"{kept} trees kept alive, expected 81"
