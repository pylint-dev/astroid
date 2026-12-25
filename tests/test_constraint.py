# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Tests for inference involving constraints."""

from __future__ import annotations

import gc
import weakref
from unittest.mock import patch

import pytest

from astroid import builder, nodes
from astroid.bases import Instance
from astroid.constraint import (
    LengthConstraint,
    _CompoundConstraint,
    constraint_applies,
)
from astroid.context import InferenceContext, _invalidate_cache
from astroid.nodes._base_nodes import LookupMixIn
from astroid.util import Uninferable


def node_info(node: nodes.NodeNG) -> str:
    return f"Inference of {node.as_string()!r} at line {node.lineno}"


def common_params(node: str) -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        ("condition", "satisfy_val", "fail_val"),
        (
            (f"{node} is None", None, 3),
            (f"{node} is not None", 3, None),
            (f"{node}", 3, None),
            (f"not {node}", None, 3),
            (f"isinstance({node}, int)", 3, None),
            (f"isinstance({node}, (int, str))", 3, None),
            (f"{node} == 3", 3, None),
            (f"{node} != 3", None, 3),
            (f"3 == {node}", 3, None),
            (f"3 != {node}", None, 3),
            (f"isinstance({node}, int) and {node} == 3", 3, 5),
            (f"isinstance({node}, str) or {node} == 3", 3, None),
            (f"not {node} is None", 3, None),
            (f"not isinstance({node}, int)", None, 3),
            (f"not (isinstance({node}, int) and {node} == 3)", None, 3),
            (f"not not {node}", 3, None),
        ),
    )


@common_params(node="x")
def test_if_single_statement(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test constraint for a variable that is used in the first statement of an if body."""
    node1, node2 = builder.extract_node(f"""
    def f1(x = {fail_val}):
        if {condition}:  # Filters out default value
            return (
                x  #@
            )

    def f2(x = {satisfy_val}):
        if {condition}:  # Does not filter out default value
            return (
                x  #@
            )
    """)

    inferred = node1.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == satisfy_val

    assert inferred[1] is Uninferable


@common_params(node="x")
def test_if_multiple_statements(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test constraint for a variable that is used in an if body with multiple
    statements.
    """
    node1, node2 = builder.extract_node(f"""
    def f1(x = {fail_val}):
        if {condition}:  # Filters out default value
            print(x)
            return (
                x  #@
            )

    def f2(x = {satisfy_val}):
        if {condition}:  # Does not filter out default value
            print(x)
            return (
                x  #@
            )
    """)

    inferred = node1.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == satisfy_val

    assert inferred[1] is Uninferable


@common_params(node="x")
def test_if_irrelevant_condition(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint for a different variable doesn't apply."""
    nodes_ = builder.extract_node(f"""
    def f1(x, y = {fail_val}):
        if {condition}:  # Does not filter out fail_val
            return (
                y  #@
            )

    def f2(x, y = {satisfy_val}):
        if {condition}:
            return (
                y  #@
            )
    """)
    for node, val in zip(nodes_, (fail_val, satisfy_val)):
        inferred = node.inferred()
        assert len(inferred) == 2
        assert isinstance(inferred[0], nodes.Const)
        assert inferred[0].value == val

        assert inferred[1] is Uninferable


@common_params(node="x")
def test_outside_if(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition doesn't apply outside of the if."""
    nodes_ = builder.extract_node(f"""
    def f1(x = {fail_val}):
        if {condition}:
            pass
        return (
            x  #@
        )

    def f2(x = {satisfy_val}):
        if {condition}:
            pass

        return (
            x  #@
        )
    """)
    for node, val in zip(nodes_, (fail_val, satisfy_val)):
        inferred = node.inferred()
        assert len(inferred) == 2
        assert isinstance(inferred[0], nodes.Const)
        assert inferred[0].value == val

        assert inferred[1] is Uninferable


@common_params(node="x")
def test_nested_if(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition applies within inner if statements."""
    node1, node2 = builder.extract_node(f"""
    def f1(y, x = {fail_val}):
        if {condition}:
            if y is not None:
                return (
                    x  #@
                )

    def f2(y, x = {satisfy_val}):
        if {condition}:
            if y is not None:
                return (
                    x  #@
                )
    """)
    inferred = node1.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == satisfy_val

    assert inferred[1] is Uninferable


def test_if_uninferable() -> None:
    """Test that when no inferred values satisfy all constraints, Uninferable is
    inferred.
    """
    node1, node2 = builder.extract_node("""
    def f1():
        x = None
        if x is not None:
            x  #@

    def f2():
        x = 1
        if x is not None:
            pass
        else:
            x  #@
    """)
    inferred = node1.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable


@common_params(node="x")
def test_if_reassignment_in_body(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition doesn't apply when the variable
    is assigned to a failing value inside the if body.
    """
    node = builder.extract_node(f"""
    def f(x, y):
        if {condition}:
            if y:
                x = {fail_val}
            return (
                x  #@
            )
    """)
    inferred = node.inferred()
    assert len(inferred) == 2
    assert inferred[0] is Uninferable

    assert isinstance(inferred[1], nodes.Const)
    assert inferred[1].value == fail_val


@common_params(node="x")
def test_if_elif_else_negates(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition is negated when the variable
    is used in the elif and else branches.
    """
    node1, node2, node3, node4 = builder.extract_node(f"""
    def f1(y, x = {fail_val}):
        if {condition}:
            pass
        elif y:  # Does not filter out default value
            return (
                x  #@
            )
        else:  # Does not filter out default value
            return (
                x  #@
            )

    def f2(y, x = {satisfy_val}):
        if {condition}:
            pass
        elif y:  # Filters out default value
            return (
                x  #@
            )
        else:  # Filters out default value
            return (
                x  #@
            )
    """)
    for node in (node1, node2):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 2, msg
        assert isinstance(inferred[0], nodes.Const), msg
        assert inferred[0].value == fail_val, msg

        assert inferred[1] is Uninferable, msg

    for node in (node3, node4):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 1, msg
        assert inferred[0] is Uninferable, msg


@common_params(node="x")
def test_if_reassignment_in_else(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition doesn't apply when the variable
    is assigned to a failing value inside the else branch.
    """
    node = builder.extract_node(f"""
    def f(x, y):
        if {condition}:
            return x
        else:
            if y:
                x = {satisfy_val}
            return (
                x  #@
            )
    """)
    inferred = node.inferred()
    assert len(inferred) == 2
    assert inferred[0] is Uninferable

    assert isinstance(inferred[1], nodes.Const)
    assert inferred[1].value == satisfy_val


@common_params(node="x")
def test_if_comprehension_shadow(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition doesn't apply when the variable
    is shadowed by an inner comprehension scope.
    """
    node = builder.extract_node(f"""
    def f(x):
        if {condition}:
            return [
                x  #@
                for x in [{satisfy_val}, {fail_val}]
            ]
    """)
    inferred = node.inferred()
    assert len(inferred) == 2

    for actual, expected in zip(inferred, (satisfy_val, fail_val)):
        assert isinstance(actual, nodes.Const)
        assert actual.value == expected


@common_params(node="x")
def test_if_function_shadow(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition doesn't apply when the variable
    is shadowed by an inner function scope.
    """
    node = builder.extract_node(f"""
    x = {satisfy_val}
    if {condition}:
        def f(x = {fail_val}):
            return (
                x  #@
            )
    """)
    inferred = node.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == fail_val

    assert inferred[1] is Uninferable


@common_params(node="x")
def test_if_function_call(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition doesn't apply for a parameter
    a different function call, but with the same name.
    """
    node = builder.extract_node(f"""
    def f(x = {satisfy_val}):
        if {condition}:
            g({fail_val})  #@

    def g(x):
        return x
    """)
    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == fail_val


@common_params(node="self.x")
def test_if_instance_attr(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test constraint for an instance attribute in an if statement."""
    node1, node2 = builder.extract_node(f"""
    class A1:
        def __init__(self, x = {fail_val}):
            self.x = x

        def method(self):
            if {condition}:
                self.x  #@

    class A2:
        def __init__(self, x = {satisfy_val}):
            self.x = x

        def method(self):
            if {condition}:
                self.x  #@
    """)

    inferred = node1.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == satisfy_val

    assert inferred[1] is Uninferable


@common_params(node="self.x")
def test_if_instance_attr_reassignment_in_body(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition doesn't apply to an instance attribute
    when it is assigned inside the if body.
    """
    node1, node2 = builder.extract_node(f"""
    class A1:
        def __init__(self, x):
            self.x = x

        def method1(self):
            if {condition}:
                self.x = {satisfy_val}
                self.x  #@

        def method2(self):
            if {condition}:
                self.x = {fail_val}
                self.x  #@
    """)

    inferred = node1.inferred()
    assert len(inferred) == 2
    assert inferred[0] is Uninferable

    assert isinstance(inferred[1], nodes.Const)
    assert inferred[1].value == satisfy_val

    inferred = node2.inferred()
    assert len(inferred) == 3
    assert inferred[0] is Uninferable

    assert isinstance(inferred[1], nodes.Const)
    assert inferred[1].value == satisfy_val

    assert isinstance(inferred[2], nodes.Const)
    assert inferred[2].value == fail_val


@common_params(node="x")
def test_if_instance_attr_varname_collision1(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition doesn't apply to an instance attribute
    when the constraint refers to a variable with the same name.
    """
    node1, node2 = builder.extract_node(f"""
    class A1:
        def __init__(self, x = {fail_val}):
            self.x = x

        def method(self, x = {fail_val}):
            if {condition}:
                x  #@
                self.x  #@
    """)

    inferred = node1.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == fail_val

    assert inferred[1] is Uninferable


@common_params(node="self.x")
def test_if_instance_attr_varname_collision2(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition doesn't apply to a variable with the same
    name.
    """
    node1, node2 = builder.extract_node(f"""
    class A1:
        def __init__(self, x = {fail_val}):
            self.x = x

        def method(self, x = {fail_val}):
            if {condition}:
                x  #@
                self.x  #@
    """)

    inferred = node1.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == fail_val

    assert inferred[1] is Uninferable

    inferred = node2.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable


@common_params(node="self.x")
def test_if_instance_attr_varname_collision3(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition doesn't apply to an instance attribute
    for an object of a different class.
    """
    node = builder.extract_node(f"""
    class A1:
        def __init__(self, x = {fail_val}):
            self.x = x

        def method(self):
            obj = A2()
            if {condition}:
                obj.x  #@

    class A2:
        def __init__(self):
            self.x = {fail_val}
    """)

    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == fail_val


@common_params(node="self.x")
def test_if_instance_attr_varname_collision4(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if condition doesn't apply to a variable of the same name,
    when that variable is used to infer the value of the instance attribute.
    """
    node = builder.extract_node(f"""
    class A1:
        def __init__(self, x):
            self.x = x

        def method(self):
            x = {fail_val}
            if {condition}:
                self.x = x
                self.x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 2
    assert inferred[0] is Uninferable

    assert isinstance(inferred[1], nodes.Const)
    assert inferred[1].value == fail_val


@common_params(node="x")
def test_if_exp_body(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test constraint for a variable that is used in an if exp body."""
    node1, node2 = builder.extract_node(f"""
    def f1(x = {fail_val}):
        return (
            x if {condition} else None  #@
        )

    def f2(x = {satisfy_val}):
        return (
            x if {condition} else None  #@
        )
    """)

    inferred = node1.body.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.body.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == satisfy_val
    assert inferred[1] is Uninferable


@common_params(node="x")
def test_if_exp_else(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test constraint for a variable that is used in an if exp else block."""
    node1, node2 = builder.extract_node(f"""
    def f1(x = {satisfy_val}):
        return (
            None if {condition} else x  #@
        )

    def f2(x = {fail_val}):
        return (
            None if {condition} else x  #@
        )
    """)

    inferred = node1.orelse.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.orelse.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == fail_val
    assert inferred[1] is Uninferable


@common_params(node="x")
def test_outside_if_exp(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if exp condition doesn't apply outside of the if exp."""
    nodes_ = builder.extract_node(f"""
    def f1(x = {fail_val}):
        x if {condition} else None
        return (
            x  #@
        )

    def f2(x = {satisfy_val}):
        None if {condition} else x
        return (
            x  #@
        )
    """)
    for node, val in zip(nodes_, (fail_val, satisfy_val)):
        inferred = node.inferred()
        assert len(inferred) == 2
        assert isinstance(inferred[0], nodes.Const)
        assert inferred[0].value == val
        assert inferred[1] is Uninferable


@common_params(node="x")
def test_nested_if_exp(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if exp condition applies within inner if exp."""
    node1, node2 = builder.extract_node(f"""
    def f1(y, x = {fail_val}):
        return (
            (x if y else None) if {condition} else None  #@
        )

    def f2(y, x = {satisfy_val}):
        return (
            (x if y else None) if {condition} else None  #@
        )
    """)

    inferred = node1.body.body.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.body.body.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == satisfy_val
    assert inferred[1] is Uninferable


@common_params(node="self.x")
def test_if_exp_instance_attr(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test constraint for an instance attribute in an if exp."""
    node1, node2 = builder.extract_node(f"""
    class A1:
        def __init__(self, x = {fail_val}):
            self.x = x

        def method(self):
            return (
                self.x if {condition} else None  #@
            )

    class A2:
        def __init__(self, x = {satisfy_val}):
            self.x = x

        def method(self):
            return (
                self.x if {condition} else None  #@
            )
    """)

    inferred = node1.body.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.body.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == satisfy_val
    assert inferred[1] is Uninferable


@common_params(node="self.x")
def test_if_exp_instance_attr_varname_collision(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that constraint in an if exp condition doesn't apply to a variable with the same name."""
    node = builder.extract_node(f"""
    class A:
        def __init__(self, x = {fail_val}):
            self.x = x

        def method(self, x = {fail_val}):
            return (
                x if {condition} else None  #@
            )
    """)

    inferred = node.body.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == fail_val
    assert inferred[1] is Uninferable


@common_params(node="x")
def test_and_op_apply_constraint_to_later_operand(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that a constraint in an `and` operation is applied to the later operand."""
    node1, node2 = builder.extract_node(f"""
    def f1(x = {fail_val}):
        if {condition} and x:  #@
            pass

    def f2(x = {satisfy_val}):
        if ({condition}) and x:  #@
            pass
    """)

    inferred = node1.test.values[1].inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.test.values[1].inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == satisfy_val
    assert inferred[1] is Uninferable


@common_params(node="x")
def test_or_op_apply_constraint_to_later_operand(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that a constraint in an `or` operation is applied to the later operand."""
    node1, node2 = builder.extract_node(f"""
    def f1(x = {fail_val}):
        if ({condition}) or x:  #@
            pass

    def f2(x = {satisfy_val}):
        if ({condition}) or x:  #@
            pass
    """)

    inferred = node1.test.values[1].inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == fail_val
    assert inferred[1] is Uninferable

    inferred = node2.test.values[1].inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable


@common_params(node="x")
def test_bool_op_constraint_not_apply_to_earlier_operand(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that a constraint in a boolean operation does not apply to the earlier operand."""
    node1, node2 = builder.extract_node(f"""
    def f1(x = {satisfy_val}):
        if x or ({condition}):  #@
            pass

    def f2(x = {fail_val}):
        if x and ({condition}):  #@
            pass
    """)

    inferred = node1.test.values[0].inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == satisfy_val
    assert inferred[1] is Uninferable

    inferred = node2.test.values[0].inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == fail_val
    assert inferred[1] is Uninferable


@common_params(node="x")
def test_and_op_propagate_constraint_to_later_operand(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that a constraint from an earlier `and` operand applies to a later operand."""
    node1, node2 = builder.extract_node(f"""
    def f1(y, x = {fail_val}):
        if ({condition}) and y and x:  #@
            pass

    def f2(y, x = {satisfy_val}):
        if ({condition}) and y and x:  #@
            pass
    """)

    inferred = node1.test.values[2].inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.test.values[2].inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == satisfy_val
    assert inferred[1] is Uninferable


@common_params(node="x")
def test_or_op_propagate_constraint_to_later_operand(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that a constraint from an earlier `or` operand applies to a later operand."""
    node1, node2 = builder.extract_node(f"""
    def f1(y, x = {fail_val}):
        if ({condition}) or y or x:  #@
            pass

    def f2(y, x = {satisfy_val}):
        if ({condition}) or y or x:  #@
            pass
    """)

    inferred = node1.test.values[2].inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == fail_val
    assert inferred[1] is Uninferable

    inferred = node2.test.values[2].inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable


def test_isinstance_equal_types() -> None:
    """Test constraint for an object whose type is equal to the checked type."""
    node = builder.extract_node("""
    class A:
        pass

    x = A()

    if isinstance(x, A):
        x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], Instance)
    assert isinstance(inferred[0]._proxied, nodes.ClassDef)
    assert inferred[0].name == "A"


def test_isinstance_subtype() -> None:
    """Test constraint for an object whose type is a strict subtype of the checked type."""
    node = builder.extract_node("""
    class A:
        pass

    class B(A):
        pass

    x = B()

    if isinstance(x, A):
        x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], Instance)
    assert isinstance(inferred[0]._proxied, nodes.ClassDef)
    assert inferred[0].name == "B"


def test_isinstance_unrelated_types():
    """Test constraint for an object whose type is not related to the checked type."""
    node = builder.extract_node("""
    class A:
        pass

    class B:
        pass

    x = A()

    if isinstance(x, B):
        x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable


def test_isinstance_supertype():
    """Test constraint for an object whose type is a strict supertype of the checked type."""
    node = builder.extract_node("""
    class A:
        pass

    class B(A):
        pass

    x = A()

    if isinstance(x, B):
        x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable


def test_isinstance_multiple_inheritance():
    """Test constraint for an object that inherits from more than one parent class."""
    n1, n2, n3 = builder.extract_node("""
    class A:
        pass

    class B:
        pass

    class C(A, B):
        pass

    x = C()

    if isinstance(x, C):
        x  #@

    if isinstance(x, A):
        x  #@

    if isinstance(x, B):
        x  #@
    """)

    for node in (n1, n2, n3):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 1, msg
        assert isinstance(inferred[0], Instance), msg
        assert isinstance(inferred[0]._proxied, nodes.ClassDef), msg
        assert inferred[0].name == "C", msg


def test_isinstance_diamond_inheritance():
    """Test constraint for an object that inherits from parent classes
    in diamond inheritance.
    """
    n1, n2, n3, n4 = builder.extract_node("""
    class A():
        pass

    class B(A):
        pass

    class C(A):
        pass

    class D(B, C):
        pass

    x = D()

    if isinstance(x, D):
        x  #@

    if isinstance(x, B):
        x  #@

    if isinstance(x, C):
        x  #@

    if isinstance(x, A):
        x  #@
    """)

    for node in (n1, n2, n3, n4):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 1, msg
        assert isinstance(inferred[0], Instance), msg
        assert isinstance(inferred[0]._proxied, nodes.ClassDef), msg
        assert inferred[0].name == "D", msg


def test_isinstance_keyword_arguments():
    """Test that constraint does not apply when `isinstance` is called
    with keyword arguments.
    """
    n1, n2 = builder.extract_node("""
    x = 3

    if isinstance(object=x, classinfo=str):
        x  #@

    if isinstance(x, str, object=x, classinfo=str):
        x  #@
    """)

    for node in (n1, n2):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 1, msg
        assert isinstance(inferred[0], nodes.Const), msg
        assert inferred[0].value == 3, msg


def test_isinstance_extra_argument():
    """Test that constraint does not apply when `isinstance` is called
    with more than two positional arguments.
    """
    node = builder.extract_node("""
    x = 3

    if isinstance(x, str, bool):
        x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 3


def test_isinstance_classinfo_inference_error():
    """Test that constraint is satisfied when `isinstance` is called with
    classinfo that raises an inference error.
    """
    node = builder.extract_node("""
    x = 3

    if isinstance(x, undefined_type):
        x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 3


def test_isinstance_uninferable_classinfo():
    """Test that constraint is satisfied when `isinstance` is called with
    uninferable classinfo.
    """
    node = builder.extract_node("""
    def f(classinfo):
        x = 3

        if isinstance(x, classinfo):
            x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 3


def test_isinstance_mro_error():
    """Test that constraint is satisfied when computing the object's
    method resolution order raises an MRO error.
    """
    node = builder.extract_node("""
    class A():
        pass

    class B(A, A):
        pass

    x = B()

    if isinstance(x, A):
        x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], Instance)
    assert isinstance(inferred[0]._proxied, nodes.ClassDef)
    assert inferred[0].name == "B"


def test_isinstance_uninferable():
    """Test that constraint is satisfied when `isinstance` inference returns Uninferable."""
    node = builder.extract_node("""
    x = 3

    if isinstance(x, str):
        x  #@
    """)

    with patch(
        "astroid.constraint.helpers.object_isinstance", return_value=Uninferable
    ):
        inferred = node.inferred()
        assert len(inferred) == 1
        assert isinstance(inferred[0], nodes.Const)
        assert inferred[0].value == 3


def test_equality_callable():
    """Test constraint for equality of callables."""
    node1, node2, node3, node4, node5, node6 = builder.extract_node("""
    class Foo:
        pass

    def bar():
        pass

    baz = lambda i : i

    x, y, z = Foo, bar, baz

    if x == Foo:
        x  #@
    if x != Foo:
        x  #@

    if y == bar:
        y  #@
    if y != bar:
        y  #@

    if z == baz:
        z  #@
    if z != baz:
        z  #@
    """)

    inferred = node1.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.ClassDef)
    assert inferred[0].name == "Foo"

    inferred = node3.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.FunctionDef)
    assert inferred[0].name == "bar"

    inferred = node5.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Lambda)

    for node in (node2, node4, node6):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 1, msg
        assert inferred[0] is Uninferable, msg


def test_equality_uninferable_operand():
    """Test that equality constraint is satisfied when either operand is uninferable."""
    node1, node2, node3, node4 = builder.extract_node("""
    def f1(x):
        if x == 3:
            x  #@

        if x != 3:
            x  #@

    def f2(y):
        x = 3
        if x == y:
            x  #@

        if x != y:
            x  #@
    """)

    for node in (node1, node2):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 1, msg
        assert inferred[0] is Uninferable, msg

    for node in (node3, node4):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 1, msg
        assert isinstance(inferred[0], nodes.Const), msg
        assert inferred[0].value == 3, msg


def test_equality_ambiguous_operand():
    """Test that equality constraint is satisfied when the compared operand has multiple inferred values."""
    node1, node2 = builder.extract_node("""
    def f(y = 1):
        x = 3
        if x == y:
            x  #@

        if x != y:
            x  #@
    """)

    for node in (node1, node2):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 1, msg
        assert isinstance(inferred[0], nodes.Const), msg
        assert inferred[0].value == 3, msg


def test_equality_fractions():
    """Test that equality constraint is satisfied when both operands are fractions."""
    node1, node2, node3, node4 = builder.extract_node("""
    from fractions import Fraction

    x = Fraction(1, 3)
    y = Fraction(1, 3)

    if x == y:
        x  #@
        y  #@

    if x != y:
        x  #@
        y  #@
    """)

    for node in (node1, node2, node3, node4):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 1, msg
        assert isinstance(inferred[0], Instance), msg
        assert isinstance(inferred[0]._proxied, nodes.ClassDef), msg
        assert inferred[0]._proxied.name == "Fraction", msg


@common_params(node="x")
def test_comprehension_condition(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test constraint for a comprehension target used in the element expression."""
    node = builder.extract_node(
        f"[x for x in [{satisfy_val}, {fail_val}] if {condition}]"
    )
    inferred = node.elt.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == satisfy_val


def test_comprehension_condition_all_comprehension_types() -> None:
    """Test that comprehension conditions apply in every type of comprehension."""
    list_comp, set_comp, gen_exp, dict_comp = builder.extract_node("""
    [x for x in [None, 3] if x is not None]  #@
    {x for x in [None, 3] if x is not None}  #@
    (x for x in [None, 3] if x is not None)  #@
    {x: x for x in [None, 3] if x is not None}  #@
    """)
    for comp in (list_comp, set_comp, gen_exp):
        msg = node_info(comp)
        inferred = comp.elt.inferred()
        assert len(inferred) == 1, msg
        assert isinstance(inferred[0], nodes.Const), msg
        assert inferred[0].value == 3, msg

    for expr in (dict_comp.key, dict_comp.value):
        inferred = expr.inferred()
        assert len(inferred) == 1
        assert isinstance(inferred[0], nodes.Const)
        assert inferred[0].value == 3


def test_comprehension_condition_unsupported_pattern() -> None:
    """Test that a condition matching no supported constraint doesn't filter."""
    node = builder.extract_node("[L for L in [[1, 2], [3, 4]] if sum(L) == 3]")
    inferred = node.elt.inferred()
    assert [elt.as_string() for elt in inferred] == ["[1, 2]", "[3, 4]"]


def test_comprehension_condition_multiple_conditions() -> None:
    """Test that all conditions apply to the element expression and that earlier
    conditions also guard later ones.
    """
    node = builder.extract_node("[x for x in [None, 3, 4] if x is not None if x == 3]")
    inferred = node.elt.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 3

    # ``x`` in the second condition is only guarded by the first condition.
    second_condition = node.generators[0].ifs[1]
    inferred = second_condition.left.inferred()
    assert [const.value for const in inferred] == [3, 4]


def test_comprehension_condition_guards_later_generators() -> None:
    """Test that a generator's conditions guard the iterables of later generators."""
    node = builder.extract_node("[y for x in [None, [3]] if x is not None for y in x]")
    inferred = node.elt.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 3


def test_comprehension_condition_does_not_guard_same_generator() -> None:
    """Test that a generator's conditions don't constrain its own target, iterable
    or the element of a preceding generator.
    """
    node = builder.extract_node("""
    def f(y = None):
        return [x for x in [y] if y is not None]  #@
    """)
    # ``y`` in the iterable is not constrained by the condition.
    iter_elt = node.value.generators[0].iter.elts[0]
    inferred = iter_elt.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value is None
    assert inferred[1] is Uninferable


def test_comprehension_condition_outer_name() -> None:
    """Test that comprehension conditions constrain names from outer scopes
    used in the element expression.
    """
    node = builder.extract_node("""
    def f(y = None):
        return [y for x in [1, 2] if y is not None]  #@
    """)
    inferred = node.value.elt.inferred()
    assert inferred == [Uninferable]


def test_isinstance_multiple_inferred_values() -> None:
    """Test that an isinstance() constraint filters every inferred value.

    Checking a value must not pollute the inference context used to check
    the following ones.
    """
    node = builder.extract_node("""
    def f(y):
        x = 2 if y else "a"
        if isinstance(x, int):
            return (
                x  #@
            )
    """)
    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 2


def test_equality_multiple_inferred_values() -> None:
    """Test that an equality constraint with a name operand filters every
    inferred value.

    Checking a value must not pollute the inference context used to check
    the following ones.
    """
    node = builder.extract_node("""
    y = 1

    def f(cond):
        x = 1 if cond else 2
        if x == y:
            return (
                x  #@
            )
    """)
    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 1


def test_comprehension_condition_nested_in_call() -> None:
    """Test that comprehension conditions constrain a name nested inside a call."""
    node = builder.extract_node("[f(x) for x in [None, 1] if x is not None]")
    inferred = node.elt.args[0].inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 1

    node = builder.extract_node(
        "[y for x in [None, 1] if x is not None for y in make_iter(x)]"
    )
    inferred = node.generators[1].iter.args[0].inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 1


def test_comprehension_condition_nested_comprehension() -> None:
    """Test that comprehension conditions constrain a name used inside an inner
    comprehension.
    """
    node = builder.extract_node(
        "[[y for y in x] for x in [None, [1]] if x is not None]"
    )
    inner = node.elt

    inferred = inner.generators[0].iter.inferred()
    assert [iterable.as_string() for iterable in inferred] == ["[1]"]

    inferred = inner.elt.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 1


@pytest.mark.parametrize(
    ("condition", "satisfy_val", "fail_val"),
    (
        pytest.param(
            "x is not None and (isinstance(x, int) and x == 3)",
            3,
            5,
            id="nested-and",
        ),
        pytest.param(
            "x is not None and x and isinstance(x, int) and x == 3",
            3,
            0,
            id="and-with-multiple-operands",
        ),
        pytest.param(
            "x is None or (isinstance(x, str) or x == 3)",
            3,
            5,
            id="nested-or",
        ),
        pytest.param(
            "x is None or not x or isinstance(x, str) or x == 3",
            0,
            5,
            id="or-with-multiple-operands",
        ),
        pytest.param(
            "x is not None and (isinstance(x, bool) or x == 3)",
            True,
            5,
            id="and-with-nested-or",
        ),
        pytest.param(
            "x is None or (isinstance(x, int) and x == 3)",
            3,
            5,
            id="or-with-nested-and",
        ),
        pytest.param(
            "x == 3 or isinstance(x, int) and x == 5",
            3,
            None,
            id="and-precedence-over-or",
        ),
    ),
)
def test_compound_constraint(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test compound constraints in both the body and else branch of an if."""
    n1, n2, n3, n4 = builder.extract_node(f"""
    def f1(x = {fail_val}):
        if {condition}:
            x  #@
        else:
            x  #@

    def f2(x = {satisfy_val}):
        if {condition}:
            x  #@
        else:
            x  #@
    """)

    for node in (n1, n4):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 1, msg
        assert inferred[0] is Uninferable, msg

    for node, expected in ((n2, fail_val), (n3, satisfy_val)):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 2, msg
        assert isinstance(inferred[0], nodes.Const), msg
        assert inferred[0].value == expected, msg
        assert inferred[1] is Uninferable, msg


@pytest.mark.parametrize(
    "condition",
    (
        pytest.param("isinstance(x, classinfo) and x == 3", id="and"),
        pytest.param("isinstance(x, classinfo) or x == 5", id="or"),
    ),
)
def test_compound_constraint_with_uninferable_child(condition: str) -> None:
    """Test that inference remains conservative when a child constraint is unknown."""
    n1, n2 = builder.extract_node(f"""
    def f(classinfo, x = 3):
        if {condition}:
            x  #@
        else:
            x  #@
    """)

    for node in (n1, n2):
        msg = node_info(node)
        inferred = node.inferred()
        assert len(inferred) == 2, msg
        assert isinstance(inferred[0], nodes.Const), msg
        assert inferred[0].value == 3, msg
        assert inferred[1].value is Uninferable, msg


@pytest.mark.parametrize(
    ("condition", "value"),
    (
        pytest.param("not x and y", 3, id="and"),
        pytest.param(
            "x is not None and (not x and y)",
            3,
            id="nested-and-inner",
        ),
        pytest.param(
            "x is not None and (not x and y)",
            None,
            id="nested-and-outer",
        ),
        pytest.param("not x or y", 3, id="or"),
        pytest.param(
            "x is None or (not x or y)",
            3,
            id="nested-or",
        ),
    ),
)
def test_expression_with_non_constraint_is_ignored(
    condition: str, value: int | None
) -> None:
    """Test that an expression is ignored when an operand does not constrain the target variable."""
    node = builder.extract_node(f"""
    x, y = {value}, None

    if {condition}:
        x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == value


def test_and_op_apply_all_previous_constraints() -> None:
    """Test that constraints from all preceding operands in an `and` operation apply."""
    node1, node2, node3 = builder.extract_node("""
    def f1(x = None):
        if x is not None and x != 1 and x:  #@
            pass

    def f2(x = 1):
        if x is not None and x != 1 and x:  #@
            pass

    def f3(x = 3):
        if x is not None and x != 1 and x:  #@
            pass
    """)

    inferred = node1.test.values[2].inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.test.values[2].inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node3.test.values[2].inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 3
    assert inferred[1] is Uninferable


def test_or_op_apply_all_previous_constraints() -> None:
    """Test that constraints from all preceding operands in an `or` operation apply."""
    node1, node2, node3 = builder.extract_node("""
    def f1(x = None):
        if x is None or x == 1 or x:  #@
            pass

    def f2(x = 1):
        if x is None or x == 1 or x:  #@
            pass

    def f3(x = 3):
        if x is None or x == 1 or x:  #@
            pass
    """)

    inferred = node1.test.values[2].inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.test.values[2].inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node3.test.values[2].inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 3
    assert inferred[1] is Uninferable


def test_bool_op_apply_constraint_from_nested_operand() -> None:
    """Test that a nested boolean operation constrains a later operand."""
    node1, node2 = builder.extract_node("""
    def f1(x = None):
        if (x and x is None) and x:  #@
            pass

    def f2(x = None):
        if not x and x is None or x:  #@
            pass
    """)

    inferred = node1.test.values[1].inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.test.values[1].inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable


def test_bool_op_apply_constraint_inside_nested_operand() -> None:
    """Test that an operand of a nested boolean operation is constrained."""
    node1, node2 = builder.extract_node("""
    def f1(y, x = None):
        if y or (x is not None and x):  #@
            pass

    def f2(y, x = 1):
        if y or (x is not None and x):  #@
            pass
    """)

    inferred = node1.test.values[1].values[1].inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.test.values[1].values[1].inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 1
    assert inferred[1] is Uninferable


@pytest.mark.parametrize(
    "value",
    ("len", "lambda: None", "Callable", "Callable()", "int"),
)
def test_callable(value: str) -> None:
    """Test that callable(x) keeps callable values and not callable(x) removes them."""
    node1, node2 = builder.extract_node(f"""
    class Callable:
        def __call__(self):
            pass

    def f(x={value}):
        if callable(x):
            x  #@
        if not callable(x):
            x  #@
    """)

    inferred = node1.inferred()
    assert len(inferred) == 2
    assert inferred[0] is not Uninferable
    assert inferred[1] is Uninferable

    assert node2.inferred() == [Uninferable]


@pytest.mark.parametrize(
    "value", ("None", "1", "[]", "NotCallable()", "NotCallable.color")
)
def test_not_callable(value: str) -> None:
    """Test that callable(x) removes values that are not callable."""
    node1, node2 = builder.extract_node(f"""
    class NotCallable:
        @property
        def color(self):
            return "red"

    def f(x={value}):
        if callable(x):
            x  #@
        if not callable(x):
            x  #@
    """)

    assert node1.inferred() == [Uninferable]

    inferred = node2.inferred()
    assert len(inferred) == 2
    assert inferred[0] is not Uninferable
    assert inferred[1] is Uninferable


def test_callable_unknown_base() -> None:
    """Test that an instance of a class with an unknown base is never removed,
    since the base may define __call__.
    """
    node1, node2 = builder.extract_node("""
    import missing

    class Unknown(missing.Base):
        pass

    def f(x=Unknown()):
        if callable(x):
            x  #@
        if not callable(x):
            x  #@
    """)

    for node in (node1, node2):
        inferred = node.inferred()
        assert len(inferred) == 2
        assert isinstance(inferred[0], Instance)
        assert inferred[1] is Uninferable


@pytest.mark.parametrize(
    "condition",
    ("callable(y)", "callable(x, y)", "callable(obj=x)", "check(x)", "x.callable(x)"),
)
def test_callable_unsupported_pattern(condition: str) -> None:
    """Test that calls not matching callable(x) do not constrain x."""
    node = builder.extract_node(f"""
    def f(x=None, y=None):
        if {condition}:
            x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value is None
    assert inferred[1] is Uninferable


def test_compound_constraint_only_matches_bool_op() -> None:
    """Test that only boolean operations make a compound constraint."""
    node = builder.extract_node("x")
    assert _CompoundConstraint.match(node, node) is None


def _assert_filtered(node: nodes.NodeNG) -> None:
    """Assert that the default value of the parameter was filtered out."""
    inferred = node.inferred()
    assert len(inferred) == 1, node_info(node)
    assert inferred[0] is Uninferable, node_info(node)


def _assert_kept(node: nodes.NodeNG, value: object) -> None:
    """Assert that the default value of the parameter was kept."""
    inferred = node.inferred()
    assert len(inferred) == 2, node_info(node)
    assert isinstance(inferred[0], nodes.Const), node_info(node)
    assert inferred[0].value == value, node_info(node)
    assert inferred[1] is Uninferable, node_info(node)


@common_params(node="x")
@pytest.mark.parametrize(
    "exit_stmt",
    (
        "return",
        "raise ValueError",
    ),
)
def test_guard_exits(
    condition: str, satisfy_val: int | None, fail_val: int | None, exit_stmt: str
) -> None:
    """Test that the inverted test of an exiting if constrains the code after it."""
    node1, node2 = builder.extract_node(f"""
    def f1(x = {satisfy_val}):
        if {condition}:
            {exit_stmt}
        x  #@

    def f2(x = {fail_val}):
        if {condition}:
            {exit_stmt}
        x  #@
    """)

    _assert_filtered(node1)
    _assert_kept(node2, fail_val)


def test_guards_of_sibling_blocks() -> None:
    """Test that the guards of a block do not reach another block of the same
    parent.
    """
    node1, node2 = builder.extract_node("""
    def f(apple, x = None):
        if apple:
            assert x is not None
            x  #@
        else:
            x  #@
    """)

    _assert_filtered(node1)
    _assert_kept(node2, None)


def test_multiple_preceding_guards() -> None:
    """Test that constraints from successive guards accumulate."""
    node = builder.extract_node("""
    def f(first, second):
        x = None if first else (0 if second else 5)
        if x is None:
            return
        if x == 0:
            return
        x  #@
    """)

    assert _values(node) == [5]


@pytest.mark.parametrize("exit_stmt", ("continue", "break"))
def test_guard_loop_exits(exit_stmt: str) -> None:
    """Test that continue and break exit the rest of the loop body."""
    node1, node2 = builder.extract_node(f"""
    def f1(y, x = None):
        for _ in y:
            if x is None:
                {exit_stmt}
            x  #@

    def f2(y, x = 1):
        while y:
            if x is None:
                {exit_stmt}
            x  #@
    """)

    _assert_filtered(node1)
    _assert_kept(node2, 1)


@common_params(node="x")
def test_assert(condition: str, satisfy_val: int | None, fail_val: int | None) -> None:
    """Test that an assert constrains the code after it."""
    node1, node2 = builder.extract_node(f"""
    def f1(x = {fail_val}):
        assert {condition}
        x  #@

    def f2(x = {satisfy_val}):
        assert {condition}
        x  #@
    """)

    _assert_filtered(node1)
    _assert_kept(node2, satisfy_val)


@pytest.mark.parametrize(
    "body",
    (
        "pass",
        "return\n            print()",
        "try:\n                return\n            finally:\n                pass",
        "with open('file'):\n                return",
        "print()",
        "print",
    ),
)
def test_guard_body_not_exiting(body: str) -> None:
    """Test that an if whose body may fall through does not constrain the code after
    it.
    """
    node = builder.extract_node(f"""
    def f(y, x = None):
        if x is None:
            {body}
        x  #@
    """)

    _assert_kept(node, None)


def test_guard_enclosing_block() -> None:
    """Test that a guard constrains the code nested in the statements after it."""
    node1, node2, node3 = builder.extract_node("""
    def f(y, x = None):
        if x is None:
            return
        for _ in y:
            with y:
                if y:
                    x  #@
        try:
            pass
        except ValueError:
            x  #@
        [x for _ in y]  #@
    """)

    _assert_filtered(node1)
    _assert_filtered(node2)
    _assert_filtered(node3.elt)


def test_guard_after_use() -> None:
    """Test that a guard does not constrain the code before it."""
    node = builder.extract_node("""
    def f(x = None):
        x  #@
        if x is None:
            return
    """)

    _assert_kept(node, None)


def test_guard_in_previous_block() -> None:
    """Test that a guard inside a previous compound statement does not constrain
    the code after that statement.
    """
    node = builder.extract_node("""
    def f(y, x = None):
        if y:
            if x is None:
                return
        x  #@
    """)

    _assert_kept(node, None)


def test_guard_does_not_cross_scope() -> None:
    """Test that a guard does not constrain a function, lambda, class or generator
    expression defined after it, which may run after a reassignment.
    """
    node1, node2, node3, node4 = builder.extract_node("""
    def f(x = None):
        if x is None:
            return
        def g():
            return x  #@
        lambda: x  #@
        class A:
            y = x  #@
        (x for _ in range(3))  #@
    """)

    _assert_kept(node1.value, None)
    _assert_kept(node2.body, None)
    _assert_kept(node3.value, None)
    _assert_kept(node4.elt, None)


def test_guard_inside_nested_scope() -> None:
    """Test that a guard constrains the code after it inside a nested function."""
    node = builder.extract_node("""
    def f(x = None):
        def g():
            if x is None:
                return
            return x  #@
    """)

    _assert_filtered(node.value)


def test_guard_reassignment_after_guard() -> None:
    """Test that a value assigned between a guard and the use is not constrained."""
    node1, node2 = builder.extract_node("""
    def f1(x = 1):
        if x is None:
            return
        x = None
        x  #@

    def f2(y, x = None):
        if x is None:
            return
        if y:
            x = None
        x  #@
    """)

    inferred = node1.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value is None

    # The parameter default is filtered out, the reassignment is kept.
    inferred = node2.inferred()
    assert len(inferred) == 2
    assert inferred[0] is Uninferable
    assert isinstance(inferred[1], nodes.Const)
    assert inferred[1].value is None


def test_guard_loop_carried_assignment() -> None:
    """Test that a value assigned after the use in a loop is constrained: it has
    passed the guard on the next iteration.
    """
    node = builder.extract_node("""
    def f(y, x = 1):
        while y:
            if x is None:
                break
            x  #@
            x = None
    """)

    inferred = node.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 1
    assert inferred[1] is Uninferable


@pytest.mark.parametrize("loop", ("for _ in y:", "while y:"))
def test_guard_outside_loop_assignment_after_use(loop: str) -> None:
    """Test that a value assigned after the use in a loop is not constrained by a
    guard before the loop: it reaches the use on the next iteration.
    """
    node = builder.extract_node(f"""
    class A:
        def __init__(self, x = 1):
            self.x = x

        def method(self, y):
            if self.x is None:
                return
            {loop}
                self.x  #@
                self.x = None
    """)

    inferred = node.inferred()
    assert len(inferred) == 3
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 1
    assert inferred[1] is Uninferable
    assert isinstance(inferred[2], nodes.Const)
    assert inferred[2].value is None


def test_if_in_loop_assignment_after_use() -> None:
    """Test that a value assigned after the use in a loop is constrained by the if
    containing the use.
    """
    node = builder.extract_node("""
    def f(y, x = None):
        for _ in y:
            if x is not None:
                x  #@
            x = None
    """)

    _assert_filtered(node)


def test_constraint_applies_without_end_position() -> None:
    """Test that a constraint applies to an assignment when the loop around the use
    has no end position, such as one built by a brain.
    """
    guard, use, stmt = builder.extract_node("""
    def f(y, x = 1):
        if x is None:  #@
            return
        for _ in y:
            x  #@
            x = None  #@
    """)
    loop = use.parent.parent
    loop.end_lineno = loop.end_col_offset = None

    assert constraint_applies(guard, stmt.targets[0], use)


def test_guard_all_values_filtered() -> None:
    """Test that a name is uninferable if a guard filters out all its values."""
    node = builder.extract_node("""
    x = None
    assert x is not None
    x  #@
    """)

    _assert_filtered(node)


@common_params(node="self.x")
def test_guard_instance_attr(
    condition: str, satisfy_val: int | None, fail_val: int | None
) -> None:
    """Test that a guard constrains an instance attribute after it."""
    node1, node2 = builder.extract_node(f"""
    class A1:
        def __init__(self, x = {satisfy_val}):
            self.x = x

        def method(self):
            if {condition}:
                return
            self.x  #@

    class A2:
        def __init__(self, x = {fail_val}):
            self.x = x

        def method(self):
            if {condition}:
                return
            self.x  #@
    """)

    _assert_filtered(node1)
    _assert_kept(node2, fail_val)


def test_guard_instance_attr_reassignment_after_guard() -> None:
    """Test that an instance attribute assigned between a guard and the use is not
    constrained.
    """
    node = builder.extract_node("""
    class A:
        def __init__(self, x = 1):
            self.x = x

        def method(self):
            if self.x is None:
                return
            self.x = None
            self.x  #@
    """)

    inferred = node.inferred()
    assert len(inferred) == 3
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == 1
    assert inferred[1] is Uninferable
    assert isinstance(inferred[2], nodes.Const)
    assert inferred[2].value is None


def test_guard_instance_attr_varname_collision() -> None:
    """Test that a guard on a name does not constrain an attribute of the same name."""
    node = builder.extract_node("""
    class A:
        def __init__(self, x = None):
            self.x = x

        def method(self, x = None):
            if x is None:
                return
            self.x  #@
    """)

    _assert_kept(node, None)


def test_truthiness_constraint_on_instance_with_recursive_bool() -> None:
    """Test that a truthiness guard on an instance whose ``__bool__`` reads guarded
    attributes of the same class does not recurse without end.

    Refs pylint-dev/pylint#11807
    """
    node = builder.extract_node("""
    class Node:
        def __bool__(self):
            return not (self.left is None and self.right is None)

        def copy(self):
            if self:
                new = self.__class__()
                new.right = self.right.copy()

        def unlink(self):
            if self.left:
                pass
            elif self.right:
                node = self.right
                self.left, self.right = node.left, node.right
                self.right  #@
    """)

    assert node.inferred() == [Uninferable]


def test_constraint_applies_without_position() -> None:
    """Test that a constraint applies to an assignment without a position, such as
    one built by a brain.
    """
    guard, use = builder.extract_node("""
    def f(x = None):
        if x is None:  #@
            return
        x  #@
    """)
    stmt = nodes.Const(None)

    assert constraint_applies(guard, stmt, use)


def _values(node: nodes.NodeNG) -> list[object]:
    """Return the inferred values of node, with constants as their Python value."""
    return [
        value.value if isinstance(value, nodes.Const) else value
        for value in node.inferred()
    ]


@pytest.mark.parametrize(
    "condition, assignment",
    (
        ("x is None", "x = 1"),
        ("not x", "x = 1"),
        ("x is None", "x: int = 1"),
        ("x is None", "y = x = 1"),
        ("x is None", "x = 1\n            print()"),
    ),
)
def test_guard_assignment(condition: str, assignment: str) -> None:
    """Test that an if whose body assigns the name constrains the values assigned
    before it.
    """
    node = builder.extract_node(f"""
    def f(x = None):
        if {condition}:
            {assignment}
        x  #@
    """)

    assert _values(node) == [Uninferable, 1]


def test_multiple_preceding_assignment_guards() -> None:
    """Test that a later guard constrains an earlier guard's replacement value."""
    node = builder.extract_node("""
    def f(first, second):
        x = None if first else (0 if second else 5)
        if x is None:
            x = 0
        if x == 0:
            x = 1
        x  #@
    """)

    assert _values(node) == [5, 1]


def test_guard_assignment_with_orelse() -> None:
    """Test that a value assigned before the if reaches the code after it through
    the else branch only.
    """
    node = builder.extract_node("""
    def f(y, x = None):
        if x is not None:
            x = 1
        else:
            print(y)
        x  #@
    """)

    assert _values(node) == [None, Uninferable, 1]


def test_guard_assignment_test_not_satisfied() -> None:
    """Test that a value failing the test of the if is kept."""
    node = builder.extract_node("""
    def f(x = 2):
        if x is None:
            x = 1
        x  #@
    """)

    assert _values(node) == [2, Uninferable, 1]


@pytest.mark.parametrize(
    "body",
    (
        "x: int",
        "y = 1",
        "x, y = 1, 2",
        "x[0] = 1",
        "x.y = 1",
        "if y:\n                x = 1",
    ),
)
def test_guard_body_not_assigning(body: str) -> None:
    """Test that an if whose body may not assign the name does not constrain the
    code after it.
    """
    node = builder.extract_node(f"""
    def f(y, x = None):
        if x is None:
            {body}
        x  #@
    """)

    assert _values(node)[:2] == [None, Uninferable]


def test_guard_assignment_instance_attr() -> None:
    """Test that an if whose body assigns an attribute constrains the values
    assigned before it.
    """
    node = builder.extract_node("""
    class A:
        def __init__(self):
            self.x = None

        def method(self):
            if self.x is None:
                self.x = 1
            self.x  #@
    """)

    assert _values(node) == [1]


@pytest.mark.parametrize("body", ("other.x = 1", "x = 1", "self.y = 1"))
def test_guard_assignment_other_attr(body: str) -> None:
    """Test that assigning another attribute, or a name, does not constrain an
    attribute.
    """
    node = builder.extract_node(f"""
    class A:
        def __init__(self):
            self.x = None

        def method(self, other):
            if self.x is None:
                {body}
            self.x  #@
    """)

    assert _values(node) == [None]


def test_guard_assignment_name_vs_attr() -> None:
    """Test that assigning an attribute does not constrain a name."""
    node = builder.extract_node("""
    def f(self, x = None):
        if x is None:
            self.x = 1
        x  #@
    """)

    assert _values(node) == [None, Uninferable]


def test_guard_assignment_attr_from_other_module() -> None:
    """Test that the values assigned in another module are constrained, whatever
    their position.
    """
    builder.parse(
        """
        class Base:
            def __init__(self):
                pass

            def reset(self):
                # The assignment is between the if and the use in the other module.
                self.x = None
        """,
        "guard_assignment_base",
    )
    node = builder.extract_node("""
    from guard_assignment_base import Base

    class A(Base):
        def method(self):
            if self.x is None:
                self.x = 1
            self.x  #@
    """)

    assert _values(node) == [1]


@pytest.mark.parametrize(
    ("classinfo", "satisfy_val", "fail_val"),
    (
        ("int | str", 3, 1.5),
        ("(int | str, bytes)", 3, 1.5),
        ("int | None", None, 1.5),
        ("float | None", 1.5, 3),
        ("float | complex", 1.5, 3),
    ),
)
def test_isinstance_pep604_union(
    classinfo: str, satisfy_val: float | None, fail_val: float | None
) -> None:
    """isinstance(x, A | B) narrows like isinstance(x, (A, B)).

    The None member of a union, e.g. "int | None", must match the None value
    and only the None value.
    """
    node1, node2 = builder.extract_node(f"""
    def f1(x = {fail_val}):
        if isinstance(x, {classinfo}):
            return (
                x  #@
            )

    def f2(x = {satisfy_val}):
        if isinstance(x, {classinfo}):
            return (
                x  #@
            )
    """)

    inferred = node1.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.inferred()
    assert len(inferred) == 2
    assert inferred[0].value == satisfy_val
    assert inferred[1] is Uninferable


@pytest.mark.parametrize(
    ("classinfo", "satisfy_val", "fail_val"),
    (
        ("int | str", 1.5, 3),
        ("int | None", 1.5, None),
        ("float | None", 3, None),
    ),
)
def test_not_isinstance_pep604_union(
    classinfo: str, satisfy_val: float | None, fail_val: float | None
) -> None:
    """not isinstance(x, A | B) narrows like not isinstance(x, (A, B)).

    The None member of a union, e.g. "int | None", must exclude the None value
    and only the None value.
    """
    node1, node2 = builder.extract_node(f"""
    def f1(x = {fail_val}):
        if not isinstance(x, {classinfo}):
            return (
                x  #@
            )

    def f2(x = {satisfy_val}):
        if not isinstance(x, {classinfo}):
            return (
                x  #@
            )
    """)

    inferred = node1.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = node2.inferred()
    assert len(inferred) == 2
    assert inferred[0].value == satisfy_val
    assert inferred[1] is Uninferable


def test_guards_cache_does_not_keep_trees_alive() -> None:
    """The cache of the guards preceding a statement must not outlive the tree.

    Brains build new trees on each inference, so keeping them would make memory
    grow without bound.
    """
    node = builder.extract_node("""
    def eat(fruit = None):
        if fruit is None:
            return
        fruit  #@
    """)
    node.inferred()
    tree = weakref.ref(node.root())
    del node
    # Clear the bounded caches that hold nodes, but not the guards cache as
    # MANAGER.clear_cache() would.
    _invalidate_cache()
    LookupMixIn.lookup.cache_clear()  # pylint: disable=no-member
    gc.collect()
    assert tree() is None


@pytest.mark.parametrize(
    ("condition", "satisfy_val", "fail_val"),
    (
        ("len(x) == 2", "[1, 2]", "[]"),
        ("len(x) != 2", "(1, 2, 3)", "(1, 2)"),
        ("len(x) < 2", "{1}", "{1, 2}"),
        ("len(x) <= 2", "{1: 2}", "{1: 2, 3: 4, 5: 6}"),
        ("len(x) > 2", "'abc'", "'ab'"),
        ("len(x) >= 2", "b'ab'", "b'a'"),
        ("not len(x) == 2", "[1]", "[1, 2]"),
        ("2 == len(x)", "[1, 2]", "[]"),
        ("2 != len(x)", "(1, 2, 3)", "(1, 2)"),
        ("2 > len(x)", "{1}", "{1, 2}"),
        ("2 >= len(x)", "{1: 2}", "{1: 2, 3: 4, 5: 6}"),
        ("2 < len(x)", "'abc'", "'ab'"),
        ("2 <= len(x)", "b'ab'", "b'a'"),
        ("len(x)", "[1]", "[]"),
        ("not len(x)", "()", "(1,)"),
        ("len(x) > 1.5", "[1, 2]", "[1]"),
        ("len(x) == 2", "frozenset((1, 2))", "frozenset((1,))"),
        ("len(x) == 1", "{1, 1}", "{1, 2}"),
        ("len(x) == 1", "{1: 2, 1: 3}", "{1: 2, 3: 4}"),
        ("len(x) == 1", "{y}", "set()"),
        ("len(x) == 1", "{y: 2}", "{}"),
        ("len(x) == 2", "[y, y]", "[y]"),
    ),
)
def test_length(condition: str, satisfy_val: str, fail_val: str) -> None:
    """Test constraint for the length of a variable."""
    node1, node2 = builder.extract_node(f"""
    def f1(y, x = {fail_val}):
        if {condition}:  # Filters out default value
            return (
                x  #@
            )

    def f2(y, x = {satisfy_val}):
        if {condition}:  # Does not filter out default value
            return (
                x  #@
            )
    """)

    assert node1.inferred() == [Uninferable]

    inferred = node2.inferred()
    assert len(inferred) == 2
    assert inferred[0].as_string() == satisfy_val
    assert inferred[1] is Uninferable


def test_length_else() -> None:
    """Test that the else branch keeps the values that fail the comparison."""
    node1, node2 = builder.extract_node("""
    def f(flag):
        x = ["apple", "banana"] if flag else ["cherry"]
        if len(x) == 2:
            return (
                x  #@
            )
        else:
            return (
                x  #@
            )
    """)

    assert [value.as_string() for value in node1.inferred()] == ["['apple', 'banana']"]
    assert [value.as_string() for value in node2.inferred()] == ["['cherry']"]


def test_length_guard() -> None:
    """Test that a guard on the length narrows the code after it."""
    node = builder.extract_node("""
    def f(flag):
        x = ["apple", "banana"] if flag else []
        if not len(x):
            return
        x  #@
    """)

    assert [value.as_string() for value in node.inferred()] == ["['apple', 'banana']"]


def test_length_inferred_operand() -> None:
    """Test that the length to compare with is inferred."""
    node = builder.extract_node("""
    SIZE = 2

    def f(flag):
        x = ["apple", "banana"] if flag else ["cherry"]
        if len(x) == SIZE:
            return (
                x  #@
            )
    """)

    assert [value.as_string() for value in node.inferred()] == ["['apple', 'banana']"]


@pytest.mark.parametrize(
    "value",
    (
        "range(3)",
        "object()",
        # Elements that are not constants may be equal to each other.
        "{y, z}",
        "{y: 1, z: 2}",
        "{1, y}",
    ),
)
def test_length_unknown(value: str) -> None:
    """Test that values of unknown length are not filtered out."""
    node = builder.extract_node(f"""
    def f(y, z, x = {value}):
        if len(x) == 5:
            return (
                x  #@
            )
    """)

    inferred = node.inferred()
    assert len(inferred) == 2
    assert inferred[1] is Uninferable


@pytest.mark.parametrize("value", ("[*y]", "{*y}", "{**y}"))
def test_length_unknown_unpacking(value: str) -> None:
    """Test that a literal that unpacks another value has an unknown length."""
    literal = builder.extract_node(value)
    name = builder.extract_node("x")
    constraint = LengthConstraint.match(name, builder.extract_node("len(x) == 5"))
    assert constraint is not None
    assert constraint.satisfied_by(literal, InferenceContext())


@pytest.mark.parametrize(
    "condition",
    (
        "len(x) == y",
        "y == len(x)",
        "2 == 2",
        "len(x) == '2'",
        "len(x) is 2",
        "len(x) in (2,)",
        "len(x) == len(x) == 0",
        "len(y) == 0",
        "len(x, y) == 0",
        "len(x=x) == 0",
        "size(x) == 0",
    ),
)
def test_length_unsupported(condition: str) -> None:
    """Test that unsupported or uninferable comparisons do not filter out values."""
    node = builder.extract_node(f"""
    def f(y, x = []):
        if {condition}:
            return (
                x  #@
            )
    """)

    inferred = node.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.List)
    assert inferred[1] is Uninferable


def test_length_attribute() -> None:
    """Test constraint for the length of an attribute, as in pylint#9986."""
    node = builder.extract_node("""
    class C:
        def __init__(self):
            self.data = {}

        def dump(self):
            if len(self.data) == 1:
                return (
                    self.data  #@
                )
    """)

    assert node.inferred() == [Uninferable]


@pytest.mark.parametrize("value", ("None", "1", "1.5"))
def test_length_without_len(value: str) -> None:
    """Test that a constant without a length is filtered out of both branches,
    since len() raises a TypeError for it.
    """
    node1, node2 = builder.extract_node(f"""
    def f(x = {value}):
        if len(x) > 0:
            return (
                x  #@
            )
        else:
            return (
                x  #@
            )
    """)

    assert node1.inferred() == [Uninferable]
    assert node2.inferred() == [Uninferable]


def test_length_without_len_and_stale_literal() -> None:
    """Test that None is not the only value left when a list literal is filtered
    out, as in ``x = None if flag else []`` followed by ``x.append(...)``.
    """
    node = builder.extract_node("""
    def f(flag):
        x = None if flag else []
        if len(x) > 0:
            return (
                x  #@
            )
    """)

    assert node.inferred() == [Uninferable]


@pytest.mark.xfail(
    reason="A loop that unpacks pairs gives each class the values of every pair"
)
def test_length_drops_value_of_another_class() -> None:
    """Test that narrowing does not leave a value that belongs to another class.

    ``cls`` and ``data`` are inferred separately, so the list of colors is also
    seen as a value of ``Basket.data``. It is the only one longer than 3, so it
    is the only one left after the condition.
    """
    node = builder.extract_node("""
    class Basket:
        def __init__(self):
            self.data = None

        def show(self):
            for fruits in self.data:
                if len(fruits) > 3:
                    fruits  #@

    class Colors:
        def __init__(self):
            self.data = None

    pairs = [
        (Basket, [("apple", "banana", "cherry")]),
        (Colors, [["red", "green", "blue", "pink", "gold"]]),
    ]
    for cls, data in pairs:
        obj = cls()
        obj.data = data
    """)

    assert node.inferred() == [Uninferable]
