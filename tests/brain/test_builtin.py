# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Unit Tests for the builtins brain module."""

import unittest

import pytest

from astroid import bases, nodes, objects, util
from astroid.builder import _extract_single_node, extract_node
from astroid.context import InferenceContext
from astroid.manager import AstroidManager


class BuiltinsTest(unittest.TestCase):
    def test_infer_property(self):
        property_assign = _extract_single_node("""
        class Something:
            def getter():
                return 5
            asd = property(getter) #@
        """)
        inferred_property = next(iter(property_assign.value.infer()))
        self.assertTrue(isinstance(inferred_property, objects.Property))
        class_parent = property_assign.scope()
        self.assertIsInstance(class_parent, nodes.ClassDef)
        self.assertFalse(
            any(
                isinstance(def_, objects.Property)
                for def_list in class_parent.locals.values()
                for def_ in def_list
            )
        )
        self.assertTrue(hasattr(inferred_property, "args"))


class TestStringNodes:
    @pytest.mark.parametrize(
        "format_string",
        [
            pytest.param(
                """"My name is {}, I'm {}".format("Daniel", 12)""", id="empty-indexes"
            ),
            pytest.param(
                """"My name is {0}, I'm {1}".format("Daniel", 12)""",
                id="numbered-indexes",
            ),
            pytest.param(
                """"My name is {fname}, I'm {age}".format(fname = "Daniel", age = 12)""",
                id="named-indexes",
            ),
            pytest.param(
                """
        name = "Daniel"
        age = 12
        "My name is {0}, I'm {1}".format(name, age)
        """,
                id="numbered-indexes-from-positional",
            ),
            pytest.param(
                """
        name = "Daniel"
        age = 12
        "My name is {fname}, I'm {age}".format(fname = name, age = age)
        """,
                id="named-indexes-from-keyword",
            ),
            pytest.param(
                """
        name = "Daniel"
        age = 12
        "My name is {0}, I'm {age}".format(name, age = age)
        """,
                id="mixed-indexes-from-mixed",
            ),
            pytest.param(
                """
        string = "My name is {}, I'm {}"
        string.format("Daniel", 12)
        """,
                id="empty-indexes-on-variable",
            ),
        ],
    )
    def test_string_format(self, format_string: str) -> None:
        node: nodes.Call = _extract_single_node(format_string)
        inferred = next(node.infer())
        assert isinstance(inferred, nodes.Const)
        assert inferred.value == "My name is Daniel, I'm 12"

    @pytest.mark.parametrize(
        "format_string",
        [
            """
            from missing import Unknown
            name = Unknown
            age = 12
            "My name is {fname}, I'm {age}".format(fname = name, age = age)
            """,
            """
            from missing import Unknown
            age = 12
            "My name is {fname}, I'm {age}".format(fname = Unknown, age = age)
            """,
            """
            from missing import Unknown
            "My name is {}, I'm {}".format(Unknown, 12)
            """,
            """"I am {}".format()""",
            """
            "My name is {fname}, I'm {age}".format(fsname = "Daniel", age = 12)
            """,
            """
            "My unicode character is {:c}".format(None)
            """,
            """
            "My hex format is {:4x}".format('1')
            """,
            """
            daniel_age = 12
            "My name is {0.name}".format(daniel_age)
            """,
            pytest.param(""""{:>2000000000}".format("x")""", id="oversized-width"),
            pytest.param(""""{:.2000000000f}".format(1.0)""", id="oversized-precision"),
            pytest.param(
                """"{:>{}}".format("x", 2000000000)""", id="oversized-nested-width"
            ),
            pytest.param(""""{:c}".format(-1)""", id="char-negative"),
            pytest.param(""""{:c}".format(0x110000)""", id="char-too-large"),
        ],
    )
    def test_string_format_uninferable(self, format_string: str) -> None:
        node: nodes.Call = _extract_single_node(format_string)
        inferred = next(node.infer())
        assert inferred is util.Uninferable

    def test_string_format_with_specs(self) -> None:
        node: nodes.Call = _extract_single_node(
            """"My name is {}, I'm {:.2f}".format("Daniel", 12)"""
        )
        inferred = next(node.infer())
        assert isinstance(inferred, nodes.Const)
        assert inferred.value == "My name is Daniel, I'm 12.00"

    def test_string_format_in_dataclass_pylint8109(self) -> None:
        """https://github.com/pylint-dev/pylint/issues/8109"""
        function_def = extract_node("""
from dataclasses import dataclass

@dataclass
class Number:
    amount: int | float
    round: int = 2

    def __str__(self): #@
        number_format = "{:,.%sf}" % self.round
        return number_format.format(self.amount).rstrip("0").rstrip(".")
""")
        inferit = function_def.infer_call_result(function_def, context=None)
        assert [a.name for a in inferit] == [util.Uninferable]


def test_slice_with_starred_args() -> None:
    """Regression test for https://github.com/pylint-dev/astroid/issues/186.

    The builtin arg-count check used to refuse to infer when ``Call.args``
    contained a ``Starred`` node, e.g. ``slice(*(1, 2, 3))``.
    """
    node = extract_node("slice(*(1, 2, 3))  #@")
    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0].pytype() == "builtins.slice"


@pytest.mark.parametrize("constructor", ["list", "tuple", "set", "frozenset"])
@pytest.mark.parametrize("sizes", [(1, 2), (2, 1)])
def test_container_from_call_keeps_possible_contents(
    constructor: str, sizes: tuple[int, int]
) -> None:
    node = extract_node(f"""
    def values(flag):
        if flag:
            return {tuple(range(sizes[0]))!r}
        return {tuple(range(sizes[1]))!r}

    {constructor}(values(flag))
    """)
    results = node.inferred()
    assert len(results) == len(sizes)
    for result, size in zip(results, sizes, strict=True):
        assert isinstance(result, nodes.BaseContainer)
        assert len(result.elts) == size
        assert result.pytype() == f"builtins.{constructor}"


@pytest.mark.parametrize("returns", [("unknown", "(1,)"), ("(1,)", "unknown")])
def test_container_from_call_keeps_unknown_alternative(
    returns: tuple[str, str],
) -> None:
    node = extract_node(f"""
    from absent import unknown
    def values(flag):
        if flag:
            return {returns[0]}
        return {returns[1]}

    list(values(flag))
    """)
    concrete, unknown = node.inferred()
    assert isinstance(concrete, nodes.List)
    assert [element.value for element in concrete.elts] == [1]
    assert unknown is util.Uninferable


def test_container_from_one_known_call() -> None:
    node = extract_node("""
    def values():
        return (1, 2)

    list(values())
    """)
    (inferred,) = node.inferred()
    assert isinstance(inferred, nodes.List)
    assert [element.value for element in inferred.elts] == [1, 2]


def test_container_from_call_keeps_inference_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(AstroidManager(), "max_inferable_values", 1)
    node = extract_node("""
    def values(flag):
        if flag:
            return (1,)
        return (1, 2)

    list(values(flag))
    """)
    concrete, unknown = node.inferred()
    assert isinstance(concrete, nodes.List)
    assert [element.value for element in concrete.elts] == [1]
    assert unknown is util.Uninferable


def test_container_from_call_does_not_cache_exhausted_budget() -> None:
    node = extract_node("""
    def values():
        return (1, 2)

    list(values())
    """)
    exhausted = InferenceContext()
    exhausted.nodes_inferred = exhausted.max_inferred + 1
    assert list(node.infer(exhausted)) == [util.Uninferable]
    (fresh,) = node.inferred()
    assert isinstance(fresh, nodes.List)
    assert [element.value for element in fresh.elts] == [1, 2]


def test_container_from_call_keeps_untransformed_alternative() -> None:
    node = extract_node("""
    def values(flag):
        if flag:
            return (1,)
        return 42

    list(values(flag))
    """)
    concrete, unknown = node.inferred()
    assert isinstance(concrete, nodes.List)
    assert [element.value for element in concrete.elts] == [1]
    assert unknown is util.Uninferable


def test_container_from_call_falls_back_for_missing_function() -> None:
    node = extract_node("list(missing())")
    (inferred,) = node.inferred()
    assert isinstance(inferred, bases.Instance)
    assert not isinstance(inferred, nodes.BaseContainer)
    assert inferred.pytype() == "builtins.list"


@pytest.mark.parametrize("returns", [("(1,)", "{key: 1}"), ("{key: 1}", "(1,)")])
def test_container_from_call_keeps_sibling_of_untransformable_dict(
    returns: tuple[str, str],
) -> None:
    node = extract_node(f"""
    def values(flag, key):
        if flag:
            return {returns[0]}
        return {returns[1]}

    list(values(flag, key))
    """)
    concrete, unknown = node.inferred()
    assert isinstance(concrete, nodes.List)
    assert [element.value for element in concrete.elts] == [1]
    assert unknown is util.Uninferable
