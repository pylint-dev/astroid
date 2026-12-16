# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Tests for the inspect brain."""

import inspect

import pytest

from astroid import extract_node, nodes


@pytest.mark.parametrize(
    "name", ["CO_VARARGS", "CO_VARKEYWORDS", "CO_GENERATOR", "CO_COROUTINE"]
)
def test_inspect_code_flags(name: str) -> None:
    """The CO_* flags that inspect creates in a loop are inferred."""
    node = extract_node(f"""
    import inspect
    inspect.{name} #@
    """)
    inferred = next(node.infer())
    assert isinstance(inferred, nodes.Const)
    assert inferred.value == getattr(inspect, name)


def test_inspect_other_members_still_inferred() -> None:
    node = extract_node("""
    import inspect
    inspect.signature #@
    """)
    inferred = next(node.infer())
    assert isinstance(inferred, nodes.FunctionDef)
    assert inferred.name == "signature"
