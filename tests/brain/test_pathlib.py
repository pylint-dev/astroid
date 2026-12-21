# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt


import pytest

import astroid
from astroid import bases, nodes
from astroid.const import PY313
from astroid.util import Uninferable


def test_inference_parents() -> None:
    """Test inference of ``pathlib.Path.parents``."""
    name_node = astroid.extract_node("""
    from pathlib import Path

    current_path = Path().resolve()
    path_parents = current_path.parents
    path_parents
    """)
    inferred = name_node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    if PY313:
        assert inferred[0].qname() == "builtins.tuple"
    else:
        assert inferred[0].qname() == "pathlib._PathParents"


def test_inference_parents_subscript_index() -> None:
    """Test inference of ``pathlib.Path.parents``, accessed by index."""
    path = astroid.extract_node("""
    from pathlib import Path

    current_path = Path().resolve()
    current_path.parents[2]  #@
    """)

    inferred = path.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    if PY313:
        assert inferred[0].qname() == "pathlib._local.Path"
    else:
        assert inferred[0].qname() == "pathlib.Path"


def test_inference_parents_subscript_slice() -> None:
    """Test inference of ``pathlib.Path.parents``, accessed by slice."""
    name_node = astroid.extract_node("""
    from pathlib import Path

    current_path = Path().resolve()
    parent_path = current_path.parents[:2]
    parent_path
    """)
    inferred = name_node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0].qname() == "builtins.tuple"


def test_inference_parents_subscript_not_path() -> None:
    """Test inference of other ``.parents`` subscripts is unaffected."""
    name_node = astroid.extract_node("""
    class A:
        parents = 42

    c = A()
    error = c.parents[:2]
    error
    """)
    inferred = name_node.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable


def test_inference_parents_subscript_user_tuple() -> None:
    """A tuple named parents need not come from pathlib on Python 3.13."""
    subscript = astroid.extract_node("""
    class Child:
        parents = ("Alice", "Bob")

    Child().parents[0]
    """)
    (parent,) = subscript.inferred()
    assert isinstance(parent, nodes.Const)
    assert parent.value == "Alice"


@pytest.mark.skipif(
    PY313,
    reason="Python 3.13 Path.parents returns a plain tuple built in pathlib._abc",
)
def test_inference_parents_variable_subscript() -> None:
    """Test inference of ``pathlib.Path.parents`` assigned to a variable."""
    code_samples = [
        """
        from pathlib import Path

        cwd = Path.cwd()
        parents = cwd.parents
        parents[0]  #@
        """,
        """
        from pathlib import Path

        cwd = Path.cwd()
        p = cwd.parents
        p[-1]  #@
        """,
        """
        from pathlib import Path

        cwd = Path.cwd()
        idx = 0
        parents = cwd.parents
        parents[idx]  #@
        """,
        """
        from pathlib import Path

        class Helper:
            def first_parent(self):
                self.parents_cache = Path.cwd().parents
                return self.parents_cache[0]

        Helper().first_parent()  #@
        """,
    ]
    for code in code_samples:
        node = astroid.extract_node(code)
        inferred = node.inferred()
        assert len(inferred) == 1
        assert isinstance(inferred[0], bases.Instance)
        assert inferred[0].qname() == "pathlib.Path"


@pytest.mark.skipif(
    PY313,
    reason="Python 3.13 Path.parents returns a plain tuple built in pathlib._abc",
)
def test_inference_parents_variable_slice() -> None:
    """Test slicing ``pathlib.Path.parents`` assigned to a variable."""
    node = astroid.extract_node("""
    from pathlib import Path

    cwd = Path.cwd()
    parents = cwd.parents
    parents[:2]  #@
    """)
    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0].qname() == "builtins.tuple"
