# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

from __future__ import annotations

import contextlib
import unittest
from collections.abc import Callable, Iterator
from typing import Any
from unittest import mock

import pytest

import astroid
from astroid import builder, extract_node, nodes, protocols
from astroid.bases import Instance
from astroid.const import PY312_PLUS
from astroid.context import InferenceContext
from astroid.exceptions import InferenceError
from astroid.manager import AstroidManager
from astroid.util import Uninferable, UninferableBase

try:
    import typing_extensions  # pylint: disable=unused-import

    HAS_TYPING_EXTENSIONS = True
except ImportError:
    HAS_TYPING_EXTENSIONS = False


@contextlib.contextmanager
def _add_transform(
    manager: AstroidManager,
    node: type,
    transform: Callable,
    predicate: Any | None = None,
) -> Iterator:
    manager.register_transform(node, transform, predicate)
    try:
        yield
    finally:
        manager.unregister_transform(node, transform, predicate)


class ProtocolTests(unittest.TestCase):
    def assertConstNodesEqual(
        self, nodes_list_expected: list[int], nodes_list_got: list[nodes.Const]
    ) -> None:
        self.assertEqual(len(nodes_list_expected), len(nodes_list_got))
        for node in nodes_list_got:
            self.assertIsInstance(node, nodes.Const)
        for node, expected_value in zip(nodes_list_got, nodes_list_expected):
            self.assertEqual(expected_value, node.value)

    def assertNameNodesEqual(
        self, nodes_list_expected: list[str], nodes_list_got: list[nodes.Name]
    ) -> None:
        self.assertEqual(len(nodes_list_expected), len(nodes_list_got))
        for node in nodes_list_got:
            self.assertIsInstance(node, nodes.Name)
        for node, expected_name in zip(nodes_list_got, nodes_list_expected):
            self.assertEqual(expected_name, node.name)

    def test_assigned_stmts_simple_for(self) -> None:
        assign_stmts = extract_node("""
        for a in (1, 2, 3):  #@
          pass

        for b in range(3): #@
          pass
        """)

        for1_assnode = next(assign_stmts[0].nodes_of_class(nodes.AssignName))
        assigned = list(for1_assnode.assigned_stmts())
        self.assertConstNodesEqual([1, 2, 3], assigned)

        for2_assnode = next(assign_stmts[1].nodes_of_class(nodes.AssignName))
        self.assertRaises(InferenceError, list, for2_assnode.assigned_stmts())

    def test_assigned_stmts_arguments_without_context(self) -> None:
        # Regression: the Arguments assigned_stmts protocol may be called
        # without an inference context (the public ``assigned_stmts`` API
        # defaults it to None). Resolving a function's first parameter that way
        # used to crash with ``AttributeError: 'NoneType' object has no
        # attribute 'boundnode'``; it should degrade to Uninferable instead.
        args = extract_node("""
        def f(x, y):  #@
            return x
        """).args
        assigned = list(args.assigned_stmts(node=args.args[0]))
        self.assertEqual(assigned, [Uninferable])

    def test_assigned_stmts_nested_for_tuple(self) -> None:
        assign_stmts = extract_node("""
        for a, (b, c) in [(1, (2, 3))]:  #@
          pass
        """)

        assign_nodes = assign_stmts.nodes_of_class(nodes.AssignName)

        for1_assnode = next(assign_nodes)
        assigned = list(for1_assnode.assigned_stmts())
        self.assertConstNodesEqual([1], assigned)

        for2_assnode = next(assign_nodes)
        assigned2 = list(for2_assnode.assigned_stmts())
        self.assertConstNodesEqual([2], assigned2)

    def test_assigned_stmts_nested_for_dict(self) -> None:
        assign_stmts = extract_node("""
        for a, (b, c) in {1: ("a", str), 2: ("b", bytes)}.items():  #@
            pass
        """)
        assign_nodes = assign_stmts.nodes_of_class(nodes.AssignName)

        # assigned: [1, 2]
        for1_assnode = next(assign_nodes)
        assigned = list(for1_assnode.assigned_stmts())
        self.assertConstNodesEqual([1, 2], assigned)

        # assigned2: ["a", "b"]
        for2_assnode = next(assign_nodes)
        assigned2 = list(for2_assnode.assigned_stmts())
        self.assertConstNodesEqual(["a", "b"], assigned2)

        # assigned3: [str, bytes]
        for3_assnode = next(assign_nodes)
        assigned3 = list(for3_assnode.assigned_stmts())
        self.assertNameNodesEqual(["str", "bytes"], assigned3)

    def test_assigned_stmts_starred_for(self) -> None:
        assign_stmts = extract_node("""
        for *a, b in ((1, 2, 3), (4, 5, 6, 7)): #@
            pass
        """)

        for1_starred = next(assign_stmts.nodes_of_class(nodes.Starred))
        assigned = next(for1_starred.assigned_stmts())
        assert isinstance(assigned, nodes.List)
        assert assigned.as_string() == "[1, 2]"

    def test_assigned_stmts_starred_for_not_last(self) -> None:
        """A starred target that isn't last must not truncate to its own arity."""
        assign_stmts = extract_node("""
        for a, *b, c in ((1, 2, 3, 4),): #@
            pass
        """)

        starred = next(assign_stmts.nodes_of_class(nodes.Starred))
        assigned = next(starred.assigned_stmts())
        assert isinstance(assigned, nodes.List)
        assert assigned.as_string() == "[2, 3]"

    def test_assigned_stmts_starred_for_opaque_inner_element(self) -> None:
        """Regression test for https://github.com/pylint-dev/astroid/issues/3378.

        The lookup loop used to break out leaving a single intermediate node
        in the inferred List's ``elts``, crashing consumers with ``TypeError``.
        """
        for code in (
            # the inner element has no itered(): Call, Name
            """
            for a, (b, *c) in [[1, object()]]: #@
                pass
            """,
            """
            x = 5
            for a, (b, *c) in [[1, x]]: #@
                pass
            """,
            # an intermediate index lookup raises IndexError
            """
            for (a, (b, *c)), in [[[1]]]: #@
                pass
            """,
            # the first lookup already fails
            """
            x = 5
            for a, (b, *c) in [x]: #@
                pass
            """,
            """
            for a, *c in [object()]: #@
                pass
            """,
        ):
            assign_stmts = extract_node(code)
            starred = next(assign_stmts.nodes_of_class(nodes.Starred))
            self.assertIs(next(starred.assigned_stmts()), Uninferable)

    def test_inference_starred_for_opaque_inner_element(self) -> None:
        """Inferring the starred name itself must not raise ``TypeError``."""
        name_node = extract_node("""
        for a, (b, *c) in [[1, object()]]:
            c #@
        """)
        self.assertEqual(name_node.inferred(), [Uninferable])

    def _get_starred_stmts(self, code: str) -> list | UninferableBase:
        assign_stmt = extract_node(f"{code} #@")
        starred = next(assign_stmt.nodes_of_class(nodes.Starred))
        return next(starred.assigned_stmts())

    def _helper_starred_expected_const(self, code: str, expected: list[int]) -> None:
        stmts = self._get_starred_stmts(code)
        self.assertIsInstance(stmts, nodes.List)
        stmts = stmts.elts
        self.assertConstNodesEqual(expected, stmts)

    def _helper_starred_expected(self, code: str, expected: UninferableBase) -> None:
        stmts = self._get_starred_stmts(code)
        self.assertEqual(expected, stmts)

    def _helper_starred_inference_error(self, code: str) -> None:
        assign_stmt = extract_node(f"{code} #@")
        starred = next(assign_stmt.nodes_of_class(nodes.Starred))
        self.assertRaises(InferenceError, list, starred.assigned_stmts())

    def test_assigned_stmts_starred_assnames(self) -> None:
        self._helper_starred_expected_const("a, *b = (1, 2, 3, 4) #@", [2, 3, 4])
        self._helper_starred_expected_const("*a, b = (1, 2, 3) #@", [1, 2])
        self._helper_starred_expected_const("a, *b, c = (1, 2, 3, 4, 5) #@", [2, 3, 4])
        self._helper_starred_expected_const("a, *b = (1, 2) #@", [2])
        self._helper_starred_expected_const("*b, a = (1, 2) #@", [1])
        self._helper_starred_expected_const("[*b] = (1, 2) #@", [1, 2])

    def test_assigned_stmts_starred_yes(self) -> None:
        # Not something iterable and known
        self._helper_starred_expected("a, *b = range(3) #@", Uninferable)
        # Not something inferable
        self._helper_starred_expected("a, *b = balou() #@", Uninferable)
        # In function, unknown.
        self._helper_starred_expected(
            """
        def test(arg):
            head, *tail = arg #@""",
            Uninferable,
        )
        # These cases aren't worth supporting.
        self._helper_starred_expected(
            "a, (*b, c), d = (1, (2, 3, 4), 5) #@", Uninferable
        )

    def test_assigned_stmts_starred_inside_call(self) -> None:
        """Regression test for https://github.com/pylint-dev/pylint/issues/6372."""
        code = "string_twos = ''.join(str(*y) for _, *y in [[1, 2], [1, 2]]) #@"
        stmt = extract_node(code)
        starred = next(stmt.nodes_of_class(nodes.Starred))
        starred_stmts = starred.assigned_stmts()
        self.assertIs(next(starred_stmts), Uninferable)
        # Generator exhausted after one call
        with self.assertRaises(StopIteration):
            next(starred_stmts)

    def test_assigned_stmts_starred_assignattr(self) -> None:
        """Regression test for https://github.com/pylint-dev/astroid/issues/2646.

        Starred with an AssignAttr target crashed on ``.value.name``.
        """
        code = """
        for *o.attr, (*t,) in (): #@
            pass
        """
        assign_stmts = extract_node(code)
        # Both starred nodes must be reachable without AttributeError
        starred_nodes = list(assign_stmts.nodes_of_class(nodes.Starred))
        assert len(starred_nodes) == 2
        for starred in starred_nodes:
            self.assertIs(next(starred.assigned_stmts()), Uninferable)

    def test_assigned_stmts_starred_subscript_target(self) -> None:
        """Starred with a Subscript target must not crash on ``.value.name``."""
        code = """
        for *d[0], (*t,) in (): #@
            pass
        """
        assign_stmts = extract_node(code)
        starred_nodes = list(assign_stmts.nodes_of_class(nodes.Starred))
        assert len(starred_nodes) == 2
        for starred in starred_nodes:
            self.assertIs(next(starred.assigned_stmts()), Uninferable)

    def test_assigned_stmts_starred_same_name_identity(self) -> None:
        """Node identity distinguishes starred nodes that share a name."""
        code = """
        for *a, (*a,) in [(1, 2, (3,))]: #@
            pass
        """
        assign_stmts = extract_node(code)
        starred_nodes = list(assign_stmts.nodes_of_class(nodes.Starred))
        assert len(starred_nodes) == 2
        # Each starred node should resolve independently, not match the other
        for starred in starred_nodes:
            result = next(starred.assigned_stmts())
            assert not isinstance(result, Exception)

    def test_assign_stmts_starred_fails(self) -> None:
        # Too many starred
        self._helper_starred_inference_error("a, *b, *c = (1, 2, 3) #@")
        # This could be solved properly, but it complicates needlessly the
        # code for assigned_stmts, without offering real benefit.
        self._helper_starred_inference_error(
            "(*a, b), (c, *d) = (1, 2, 3), (4, 5, 6) #@"
        )

    def test_assigned_stmts_assignments(self) -> None:
        assign_stmts = extract_node("""
        c = a #@

        d, e = b, c #@
        """)

        simple_assnode = next(assign_stmts[0].nodes_of_class(nodes.AssignName))
        assigned = list(simple_assnode.assigned_stmts())
        self.assertNameNodesEqual(["a"], assigned)

        assnames = assign_stmts[1].nodes_of_class(nodes.AssignName)
        simple_mul_assnode_1 = next(assnames)
        assigned = list(simple_mul_assnode_1.assigned_stmts())
        self.assertNameNodesEqual(["b"], assigned)
        simple_mul_assnode_2 = next(assnames)
        assigned = list(simple_mul_assnode_2.assigned_stmts())
        self.assertNameNodesEqual(["c"], assigned)

    def test_assigned_stmts_annassignments(self) -> None:
        annassign_stmts = extract_node("""
        a: str = "abc"  #@
        b: str  #@
        """)
        simple_annassign_node = next(
            annassign_stmts[0].nodes_of_class(nodes.AssignName)
        )
        assigned = list(simple_annassign_node.assigned_stmts())
        self.assertEqual(1, len(assigned))
        self.assertIsInstance(assigned[0], nodes.Const)
        self.assertEqual(assigned[0].value, "abc")

        empty_annassign_node = next(annassign_stmts[1].nodes_of_class(nodes.AssignName))
        assigned = list(empty_annassign_node.assigned_stmts())
        self.assertEqual(1, len(assigned))
        self.assertIs(assigned[0], Uninferable)

    def test_sequence_assigned_stmts_not_accepting_empty_node(self) -> None:
        def transform(node: nodes.Assign) -> None:
            node.root().locals["__all__"] = [node.value]

        manager = astroid.MANAGER
        with _add_transform(manager, nodes.Assign, transform):
            module = astroid.parse("""
            __all__ = ['a']
            """)
            module.wildcard_import_names()

    def test_not_passing_uninferable_in_seq_inference(self) -> None:
        class Visitor:
            def visit(self, node: nodes.Assign | nodes.BinOp | nodes.List) -> Any:
                for child in node.get_children():
                    child.accept(self)

            visit_module = visit
            visit_assign = visit
            visit_binop = visit
            visit_list = visit
            visit_const = visit
            visit_name = visit

            def visit_assignname(self, node: nodes.AssignName) -> None:
                for _ in node.infer():
                    pass

        parsed = extract_node("""
        a = []
        x = [a*2, a]*2*2
        """)
        parsed.accept(Visitor())

    @staticmethod
    def test_uninferable_exponents() -> None:
        """Attempting to calculate the result is prohibitively expensive."""
        parsed = extract_node("15 ** 20220609")
        assert parsed.inferred() == [Uninferable]

        # Test a pathological case (more realistic: None as naive inference result)
        parsed = extract_node("None ** 2")
        assert parsed.inferred() == [Uninferable]

    @staticmethod
    def test_uninferable_list_multiplication() -> None:
        """Attempting to calculate the result is prohibitively expensive."""
        parsed = extract_node("[0] * 123456789")
        element = parsed.inferred()[0].elts[0]
        assert element.value is Uninferable

    @staticmethod
    def test_uninferable_list_multiplication_with_multiple_operands() -> None:
        """Attempting to calculate the result is prohibitively expensive."""
        parsed = extract_node("[0] * 825 * 16547118")
        element = parsed.inferred()[0].elts[0]
        assert element.value is Uninferable

    @staticmethod
    def test_list_multiplication_with_empty_list_and_overflowing_multiplier() -> None:
        parsed = extract_node("[] * 1163845194457646539560")
        assert parsed.inferred()[0].elts == []

    @staticmethod
    def test_list_multiplication_with_zero_multiplier() -> None:
        parsed = extract_node("[0] * 0")
        assert parsed.inferred()[0].elts == []

    @staticmethod
    def test_list_multiplication_with_negative_overflowing_multiplier() -> None:
        parsed = extract_node("[0] * -9223372036854775809")
        assert parsed.inferred()[0].elts == []

    @staticmethod
    def test_uninferable_string_multiplication() -> None:
        """Building the repeated string would be prohibitively expensive."""
        parsed = extract_node('"abc" * 123456789')
        assert parsed.inferred() == [Uninferable]

        # The reflected form (int * str) must be bounded too.
        parsed = extract_node('123456789 * "abc"')
        assert parsed.inferred() == [Uninferable]

    @staticmethod
    def test_uninferable_bytes_multiplication() -> None:
        """Building the repeated bytes would be prohibitively expensive."""
        parsed = extract_node('b"abc" * 123456789')
        assert parsed.inferred() == [Uninferable]

    @staticmethod
    def test_string_multiplication_with_zero_multiplier() -> None:
        parsed = extract_node('"abc" * 0')
        assert parsed.inferred()[0].value == ""

    @staticmethod
    def test_uninferable_left_shift() -> None:
        """The shifted integer would be prohibitively expensive to build."""
        parsed = extract_node("1 << 123456789")
        assert parsed.inferred() == [Uninferable]

    @staticmethod
    def test_uninferable_string_concatenation() -> None:
        """The concatenated string would be prohibitively expensive to build."""
        parsed = extract_node('("a" * 60000000) + ("b" * 60000000)')
        assert parsed.inferred() == [Uninferable]

    @staticmethod
    def test_uninferable_bytes_concatenation() -> None:
        parsed = extract_node('(b"a" * 60000000) + (b"b" * 60000000)')
        assert parsed.inferred() == [Uninferable]

    @staticmethod
    def test_string_concatenation_small_still_infers() -> None:
        parsed = extract_node('"ab" + "cd"')
        assert parsed.inferred()[0].value == "abcd"

    def test_none_in_multiplied_list_is_unknown(self) -> None:
        """A list is mutable: ``[None] * n`` is created to be filled later."""
        for code, expected in (
            ("[None] * 2", [Uninferable, Uninferable]),
            ("2 * [None]", [Uninferable, Uninferable]),
            ("[None, 1] * 2", [Uninferable, 1, Uninferable, 1]),
            ("[None] * 2 * 2", [Uninferable] * 4),
            ("[None, 1] * 2 * 2", [Uninferable, 1] * 4),
            ("tuple([None] * 2)", [Uninferable, Uninferable]),
            ("list(([None] * 2 + [1]))", [Uninferable, Uninferable, 1]),
            ("(None,) * 2", [None, None]),
        ):
            with self.subTest(code=code):
                inferred = extract_node(code).inferred()
                assert len(inferred) == 1
                elts = [next(elt.infer()) for elt in inferred[0].elts]
                assert [e if e is Uninferable else e.value for e in elts] == expected

    @staticmethod
    def test_none_in_multiplied_list_is_a_node() -> None:
        """The elements must be nodes, because other code calls their methods."""
        module = astroid.parse("""
        class A:
            __slots__ = [None] * 2

            def __init__(self):
                self.attr = 1
        """)
        assert module["A"].slots() is None
        inferred = extract_node("[None] * 2").inferred()[0]
        assert not list(inferred.nodes_of_class(nodes.Const))
        klass = extract_node('type("A", [None] * 2, {})').inferred()[0]
        assert klass.name == "A"

    @staticmethod
    def test_multiplied_list_of_none_filled_in_place() -> None:
        node = extract_node("""
        def fill(items):
            result = [None] * 2
            for i in range(2):
                result[i] = items[i]
            return result

        fill(unknown)[0] #@
        """)
        assert set(node.infer()) == {Uninferable}

    @staticmethod
    def test_uninferable_list_concatenation() -> None:
        """The concatenated list would be prohibitively expensive to build.

        Lower the cap so the operands stay small: with the real one, they
        hold 50 million elements each and inference walks them all several
        times, which takes minutes under coverage on PyPy.
        """
        with mock.patch.object(protocols, "_MAX_INFERRED_SIZE", 10):
            at_cap = extract_node("([1] * 5) + ([1] * 5)").inferred()
            above_cap = extract_node("([1] * 5) + ([1] * 6)").inferred()
        assert [len(node.elts) for node in at_cap] == [10]
        assert above_cap == [Uninferable]

    @staticmethod
    def test_uninferable_oversized_percent_formatting() -> None:
        """The % guard in const_infer_binary_op backs up the dedicated handler.

        Normal inference routes str/bytes % through
        _infer_old_style_string_formatting, so invoke the protocol directly.
        """
        parsed = extract_node('"%1000000000d" % 1')
        result = parsed.left.infer_binary_op(
            parsed, "%", parsed.right, InferenceContext(), None
        )
        assert list(result) == [Uninferable]


def test_named_expr_inference() -> None:
    code = """
    if (a := 2) == 2:
        a #@


    # Test a function call
    def test():
        return 24

    if (a := test()):
        a #@

    # Normal assignments in sequences
    { (a:= 4) } #@
    [ (a:= 5) ] #@

    # Something more complicated
    def test(value=(p := 24)): return p
    [ y:= test()] #@

    # Priority assignment
    (x := 1, 2)
    x #@
    """
    ast_nodes = extract_node(code)
    assert isinstance(ast_nodes, list)
    node = next(ast_nodes[0].infer())
    assert isinstance(node, nodes.Const)
    assert node.value == 2

    node = next(ast_nodes[1].infer())
    assert isinstance(node, nodes.Const)
    assert node.value == 24

    node = next(ast_nodes[2].infer())
    assert isinstance(node, nodes.Set)
    assert isinstance(node.elts[0], nodes.Const)
    assert node.elts[0].value == 4

    node = next(ast_nodes[3].infer())
    assert isinstance(node, nodes.List)
    assert isinstance(node.elts[0], nodes.Const)
    assert node.elts[0].value == 5

    node = next(ast_nodes[4].infer())
    assert isinstance(node, nodes.List)
    assert isinstance(node.elts[0], nodes.Const)
    assert node.elts[0].value == 24

    node = next(ast_nodes[5].infer())
    assert isinstance(node, nodes.Const)
    assert node.value == 1


class TestPatternMatching:
    @staticmethod
    def test_assigned_stmts_match_mapping():
        """Assigned_stmts for MatchMapping not yet implemented.

        Test the result is 'Uninferable' and no exception is raised.
        """
        assign_stmts = extract_node("""
        var = {1: "Hello", 2: "World"}
        match var:
            case {**rest}:  #@
                pass
        """)
        match_mapping: nodes.MatchMapping = assign_stmts.pattern  # type: ignore[union-attr]
        assert match_mapping.rest
        assigned = next(match_mapping.rest.assigned_stmts())
        assert assigned == Uninferable

    @staticmethod
    def test_assigned_stmts_match_star():
        """Assigned_stmts for MatchStar not yet implemented.

        Test the result is 'Uninferable' and no exception is raised.
        """
        assign_stmts = extract_node("""
        var = (0, 1, 2)
        match var:
            case (0, 1, *rest):  #@
                pass
        """)
        match_sequence: nodes.MatchSequence = assign_stmts.pattern  # type: ignore[union-attr]
        match_star = match_sequence.patterns[2]
        assert isinstance(match_star, nodes.MatchStar) and match_star.name
        assigned = next(match_star.name.assigned_stmts())
        assert assigned == Uninferable

    @staticmethod
    def test_assigned_stmts_match_as():
        """Assigned_stmts for MatchAs only implemented for the most basic case (y)."""
        assign_stmts = extract_node("""
        var = 42
        match var:  #@
            case 2 | x:  #@
                pass
            case (1, 2) as y:  #@
                pass
            case z:  #@
                pass
        """)
        subject: nodes.Const = assign_stmts[0].subject  # type: ignore[index,union-attr]
        match_or: nodes.MatchOr = assign_stmts[1].pattern  # type: ignore[index,union-attr]
        match_as_with_pattern: nodes.MatchAs = assign_stmts[2].pattern  # type: ignore[index,union-attr]
        match_as: nodes.MatchAs = assign_stmts[3].pattern  # type: ignore[index,union-attr]

        match_or_1 = match_or.patterns[1]
        assert isinstance(match_or_1, nodes.MatchAs) and match_or_1.name
        assigned_match_or_1 = next(match_or_1.name.assigned_stmts())
        assert assigned_match_or_1 == Uninferable

        assert match_as_with_pattern.name and match_as_with_pattern.pattern
        assigned_match_as_pattern = next(match_as_with_pattern.name.assigned_stmts())
        assert assigned_match_as_pattern == Uninferable

        assert match_as.name
        assigned_match_as = next(match_as.name.assigned_stmts())
        assert assigned_match_as == subject


@pytest.mark.skipif(not PY312_PLUS, reason="Generic typing syntax requires python 3.12")
class TestGenericTypeSyntax:
    @staticmethod
    def test_assigned_stmts_type_var():
        """The assigned statement is the TypeVar node itself."""
        assign_stmts = extract_node("type Point[T] = tuple[float, float]")
        type_var: nodes.TypeVar = assign_stmts.type_params[0]
        assigned = next(type_var.name.assigned_stmts())
        assert isinstance(assigned, nodes.TypeVar)
        assert assigned is type_var

    @staticmethod
    def test_assigned_stmts_type_var_tuple():
        """The assigned statement is the TypeVarTuple node itself."""
        assign_stmts = extract_node("type Alias[*Ts] = tuple[*Ts]")
        type_var_tuple: nodes.TypeVarTuple = assign_stmts.type_params[0]
        assigned = next(type_var_tuple.name.assigned_stmts())
        assert isinstance(assigned, nodes.TypeVarTuple)
        assert assigned is type_var_tuple

    @staticmethod
    def test_assigned_stmts_param_spec():
        """The assigned statement is the ParamSpec node itself."""
        assign_stmts = extract_node("type Alias[**P] = Callable[P, int]")
        param_spec: nodes.ParamSpec = assign_stmts.type_params[0]
        assigned = next(param_spec.name.assigned_stmts())
        assert isinstance(assigned, nodes.ParamSpec)
        assert assigned is param_spec


class StubAnnotationInferenceTest(unittest.TestCase):
    def test_wrapper_lookup_preserves_inference_context(self) -> None:
        module = builder.parse(
            """
            from typing import Dict
            x: Dict[str, int] = ...
            """,
            is_stub=True,
        )
        assignment = module.body[1]
        inferred = list(
            protocols.infer_instance_from_annotation(
                assignment.annotation, ctx=InferenceContext()
            )
        )
        assert len(inferred) == 1
        assert isinstance(inferred[0], Instance)
        assert inferred[0].name == "Dict"

    def test_stub_annassign_infers_instance(self) -> None:
        module = builder.parse("x: int = ...", is_stub=True)
        ann = module.body[0]
        inferred = list(ann.assigned_stmts())
        assert len(inferred) == 1
        assert isinstance(inferred[0], Instance)
        assert inferred[0].name == "int"

    def test_stub_classvar_unwrapped(self) -> None:
        module = builder.parse(
            """
            from typing import ClassVar
            x: ClassVar[int] = ...
            """,
            is_stub=True,
        )
        ann = module.body[1]
        inferred = list(ann.assigned_stmts())
        assert len(inferred) == 1
        assert isinstance(inferred[0], Instance)
        assert inferred[0].name == "int"

    def test_stub_qualified_classvar_unwrapped(self) -> None:
        module = builder.parse(
            """
            import typing
            x: typing.ClassVar[int] = ...
            """,
            is_stub=True,
        )
        ann = module.body[1]
        inferred = list(ann.assigned_stmts())
        assert len(inferred) == 1
        assert isinstance(inferred[0], Instance)
        assert inferred[0].name == "int"

    def test_stub_aliased_final_unwrapped(self) -> None:
        module = builder.parse(
            """
            from typing import Final as Immutable
            x: Immutable[int] = ...
            """,
            is_stub=True,
        )
        ann = module.body[1]
        inferred = list(ann.assigned_stmts())
        assert len(inferred) == 1
        assert isinstance(inferred[0], Instance)
        assert inferred[0].name == "int"

    def test_user_defined_final_is_not_unwrapped(self) -> None:
        module = builder.parse(
            """
            class Final:
                def __class_getitem__(cls, item): ...
            x: Final[int] = ...
            """,
            is_stub=True,
        )
        ann = module.body[1]
        inferred = list(ann.assigned_stmts())
        assert len(inferred) == 1
        assert inferred[0] is Uninferable

    def test_unknown_subscript_annotation_is_uninferable(self) -> None:
        module = builder.parse("x: Missing[int] = ...", is_stub=True)
        ann = module.body[0]
        inferred = list(ann.assigned_stmts())
        assert len(inferred) == 1
        assert inferred[0] is Uninferable

    def test_stub_annotated_unwrapped(self) -> None:
        module = builder.parse(
            """
            from typing import Annotated
            x: Annotated[int, 'meta'] = ...
            """,
            is_stub=True,
        )
        ann = module.body[1]
        inferred = list(ann.assigned_stmts())
        assert len(inferred) == 1
        assert isinstance(inferred[0], Instance)
        assert inferred[0].name == "int"

    @pytest.mark.skipif(
        not HAS_TYPING_EXTENSIONS, reason="Requires the typing_extensions library"
    )
    def test_stub_typing_extensions_annotated_unwrapped(self) -> None:
        module = builder.parse(
            """
            from typing_extensions import Annotated
            x: Annotated[int, 'meta'] = ...
            """,
            is_stub=True,
        )
        ann = module.body[1]
        inferred = list(ann.assigned_stmts())
        assert len(inferred) == 1
        assert isinstance(inferred[0], Instance)
        assert inferred[0].name == "int"

    def test_stub_assign_with_type_comment(self) -> None:
        module = builder.parse("x = ...  # type: int", is_stub=True)
        assign = module.body[0]
        inferred = list(assign.assigned_stmts())
        assert len(inferred) == 1
        assert isinstance(inferred[0], Instance)
        assert inferred[0].name == "int"

    def test_stub_annassign_undefined_annotation(self) -> None:
        module = builder.parse("x: Undefined = ...", is_stub=True)
        ann = module.body[0]
        inferred = list(ann.assigned_stmts())
        assert len(inferred) == 1
        assert inferred[0] is Uninferable

    def test_stub_annassign_non_type_annotation(self) -> None:
        module = builder.parse(
            """
            MY_CONST = 42
            x: MY_CONST = ...
            """,
            is_stub=True,
        )
        ann = module.body[1]
        inferred = list(ann.assigned_stmts())
        assert len(inferred) == 1
        assert inferred[0] is Uninferable
