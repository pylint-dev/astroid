# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Peak memory of inference on real code, checked with ``pytest --memray``.

A cache that keeps trees alive grows with the amount of code inferred, so it
can pass every unit test and still exhaust the memory of a large lint job.
That happened in astroid 4.4.0: a module-level cache keyed by statements kept
the trees the numpy brain rebuilds on each inference alive, and linting
astropy's ``test_quantity.py`` went from 250 MB to 2 GB.

The limits are about 20% above the measured peak. Raise one only after
checking that the extra memory is expected, not kept alive by a cache.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from astroid import helpers, manager, nodes


def _installed_file(package: str, relative_path: str) -> Path:
    """Return the path of a file of an installed package, without importing it."""
    spec = importlib.util.find_spec(package)
    if spec is None or spec.origin is None:
        pytest.skip(f"{package} is not installed")
    return Path(spec.origin).parent / relative_path


def _infer_class(path: Path, class_name: str) -> int:
    """Infer every call, attribute and name in one class of a module, as pylint
    does, from an empty cache.
    """
    mgr = manager.AstroidManager()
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
