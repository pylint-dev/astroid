# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

from __future__ import annotations

import unittest
from unittest.mock import patch

import pytest

from astroid import bases, builder, nodes, util
from astroid.context import InferenceContext
from astroid.exceptions import AttributeInferenceError, InferenceError


class NamedTupleTest(unittest.TestCase):
    def test_namedtuple_base(self) -> None:
        klass = builder.extract_node("""
        from collections import namedtuple

        class X(namedtuple("X", ["a", "b", "c"])):
           pass
        """)
        assert isinstance(klass, nodes.ClassDef)
        self.assertEqual(
            [ancestor.name for ancestor in klass.ancestors()], ["X", "tuple", "object"]
        )
        # See: https://github.com/pylint-dev/pylint/issues/5982
        self.assertNotIn("X", klass.locals)
        for ancestor in klass.ancestors():
            self.assertFalse(ancestor.parent is None)

    def test_namedtuple_inference(self) -> None:
        klass = builder.extract_node("""
        from collections import namedtuple

        name = "X"
        fields = ["a", "b", "c"]
        class X(namedtuple(name, fields)):
           pass
        """)
        assert isinstance(klass, nodes.ClassDef)
        base = next(base for base in klass.ancestors() if base.name == "X")
        self.assertSetEqual({"a", "b", "c"}, set(base.instance_attrs))

    def test_namedtuple_inference_failure(self) -> None:
        klass = builder.extract_node("""
        from collections import namedtuple

        def foo(fields):
           return __(namedtuple("foo", fields))
        """)
        self.assertIs(util.Uninferable, next(klass.infer()))

    def test_namedtuple_advanced_inference(self) -> None:
        # urlparse return an object of class ParseResult, which has a
        # namedtuple call and a mixin as base classes
        result = builder.extract_node("""
        from urllib.parse import urlparse

        result = __(urlparse('gopher://'))
        """)
        instance = next(result.infer())
        self.assertGreaterEqual(len(instance.getattr("scheme")), 1)
        self.assertGreaterEqual(len(instance.getattr("port")), 1)
        with self.assertRaises(AttributeInferenceError):
            instance.getattr("foo")
        self.assertGreaterEqual(len(instance.getattr("geturl")), 1)
        self.assertEqual(instance.name, "ParseResult")

    def test_namedtuple_instance_attrs(self) -> None:
        result = builder.extract_node("""
        from collections import namedtuple
        namedtuple('a', 'a b c')(1, 2, 3) #@
        """)
        inferred = next(result.infer())
        for name, attr in inferred.instance_attrs.items():
            self.assertEqual(attr[0].attrname, name)

    def test_namedtuple_uninferable_fields(self) -> None:
        node = builder.extract_node("""
        x = [A] * 2
        from collections import namedtuple
        l = namedtuple('a', x)
        l(1)
        """)
        inferred = next(node.infer())
        self.assertIs(util.Uninferable, inferred)

    def test_namedtuple_access_class_fields(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", "field other")
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIn("field", inferred.locals)
        self.assertIn("other", inferred.locals)

    def test_namedtuple_rename_keywords(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", "abc def", rename=True)
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIn("abc", inferred.locals)
        self.assertIn("_1", inferred.locals)

    def test_namedtuple_rename_duplicates(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", "abc abc abc", rename=True)
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIn("abc", inferred.locals)
        self.assertIn("_1", inferred.locals)
        self.assertIn("_2", inferred.locals)

    def test_namedtuple_rename_keywords_instance_attrs(self) -> None:
        """The instance carries the renamed field, not the name as written.

        https://github.com/pylint-dev/astroid/issues/242
        """
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", "abc def", rename=True)
        Tuple(1, 2) #@
        """)
        inferred = next(node.infer())
        self.assertEqual(sorted(inferred.instance_attrs), ["_1", "abc"])

    def test_namedtuple_rename_duplicates_instance_attrs(self) -> None:
        """Duplicate fields are renamed rather than collapsed on the instance.

        https://github.com/pylint-dev/astroid/issues/242
        """
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", "abc abc abc", rename=True)
        Tuple(1, 2, 3) #@
        """)
        inferred = next(node.infer())
        self.assertEqual(sorted(inferred.instance_attrs), ["_1", "_2", "abc"])

    def test_namedtuple_rename_uninferable(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", "a b c", rename=UNINFERABLE)
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIn("a", inferred.locals)
        self.assertIn("b", inferred.locals)
        self.assertIn("c", inferred.locals)

    def test_namedtuple_func_form(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple(typename="Tuple", field_names="a b c", rename=UNINFERABLE)
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertEqual(inferred.name, "Tuple")
        self.assertIn("a", inferred.locals)
        self.assertIn("b", inferred.locals)
        self.assertIn("c", inferred.locals)

    def test_namedtuple_func_form_args_and_kwargs(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", field_names="a b c", rename=UNINFERABLE)
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertEqual(inferred.name, "Tuple")
        self.assertIn("a", inferred.locals)
        self.assertIn("b", inferred.locals)
        self.assertIn("c", inferred.locals)

    def test_namedtuple_bases_are_actually_names_not_nodes(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", field_names="a b c", rename=UNINFERABLE)
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIsInstance(inferred, nodes.ClassDef)
        self.assertIsInstance(inferred.bases[0], nodes.Name)
        self.assertEqual(inferred.bases[0].name, "tuple")

    def test_invalid_label_does_not_crash_inference(self) -> None:
        code = """
        import collections
        a = collections.namedtuple( 'a', ['b c'] )
        a
        """
        node = builder.extract_node(code)
        inferred = next(node.infer())
        assert isinstance(inferred, nodes.ClassDef)
        assert "b" not in inferred.locals
        assert "c" not in inferred.locals

    def test_no_rename_duplicates_does_not_crash_inference(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", "abc abc")
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIs(util.Uninferable, inferred)  # would raise ValueError

    def test_no_rename_keywords_does_not_crash_inference(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", "abc def")
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIs(util.Uninferable, inferred)  # would raise ValueError

    def test_no_rename_nonident_does_not_crash_inference(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", "123 456")
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIs(util.Uninferable, inferred)  # would raise ValueError

    def test_no_rename_underscore_does_not_crash_inference(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", "_1")
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIs(util.Uninferable, inferred)  # would raise ValueError

    def test_invalid_typename_does_not_crash_inference(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("123", "abc")
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIs(util.Uninferable, inferred)  # would raise ValueError

    def test_format_placeholder_typename_does_not_crash_inference(self) -> None:
        """A typename containing str.format placeholders must not be formatted.

        Reported in https://github.com/pylint-dev/astroid/issues/3199.
        """
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("{0}", "")
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIs(util.Uninferable, inferred)  # would raise IndexError

    def test_missing_format_placeholder_typename_does_not_crash_inference(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("{missing}", "")
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIs(util.Uninferable, inferred)  # would raise KeyError

    def test_attribute_format_placeholder_typename_does_not_crash_inference(
        self,
    ) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("{message.foo}", "")
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIs(util.Uninferable, inferred)  # would raise AttributeError

    def test_keyword_typename_does_not_crash_inference(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("while", "abc")
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIs(util.Uninferable, inferred)  # would raise ValueError

    def test_typeerror_does_not_crash_inference(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        Tuple = namedtuple("Tuple", [123, 456])
        Tuple #@
        """)
        inferred = next(node.infer())
        # namedtuple converts all arguments to strings so these should be too
        # and catch on the isidentifier() check
        self.assertIs(util.Uninferable, inferred)

    def test_pathological_str_does_not_crash_inference(self) -> None:
        node = builder.extract_node("""
        from collections import namedtuple
        class Invalid:
            def __str__(self):
                return 123  # will raise TypeError
        Tuple = namedtuple("Tuple", [Invalid()])
        Tuple #@
        """)
        inferred = next(node.infer())
        self.assertIs(util.Uninferable, inferred)

    def test_name_as_typename(self) -> None:
        """Reported in https://github.com/pylint-dev/pylint/issues/7429 as a crash."""
        good_node, good_node_two, bad_node = builder.extract_node("""
            import collections
            collections.namedtuple(typename="MyTuple", field_names=["birth_date", "city"])  #@
            collections.namedtuple("MyTuple", field_names=["birth_date", "city"])  #@
            collections.namedtuple(["birth_date", "city"], typename="MyTuple")  #@
        """)
        good_inferred = next(good_node.infer())
        assert isinstance(good_inferred, nodes.ClassDef)
        good_node_two_inferred = next(good_node_two.infer())
        assert isinstance(good_node_two_inferred, nodes.ClassDef)
        bad_node_inferred = next(bad_node.infer())
        assert bad_node_inferred == util.Uninferable

    def test_typing_namedtuple_non_name_annotation_does_not_crash_inference(
        self,
    ) -> None:
        """Reported in https://github.com/pylint-dev/astroid/issues/3257 as a crash.

        Only simple-name annotations name a field; an attribute or subscript
        target such as ``a.b: str`` is not a field and has no ``name``.
        """
        node = builder.extract_node("""
        from typing import NamedTuple
        class C(NamedTuple):
            a.b: str
            basket[0]: str
            y: int
        C #@
        """)
        inferred = next(node.infer())  # would raise AttributeError
        assert isinstance(inferred, nodes.ClassDef)
        assert list(inferred.instance_attrs) == ["y"]


def _unresolved_namedtuple_factory(factory):
    """Make only the ``collections.namedtuple`` lookup of the brain fail."""
    real_safe_infer = util.safe_infer

    def fake_safe_infer(node, *args, **kwargs):
        if isinstance(node, nodes.Attribute) and node.attrname == "namedtuple":
            return factory
        return real_safe_infer(node, *args, **kwargs)

    return patch(
        "astroid.brain.brain_namedtuple_enum.util.safe_infer",
        side_effect=fake_safe_infer,
    )


@pytest.mark.parametrize(
    "factory", [None, util.Uninferable], ids=["none", "uninferable"]
)
def test_namedtuple_unresolved_factory_keeps_fields(factory) -> None:
    """Without the factory, ``rename=`` falls back to ``False``."""
    node = builder.extract_node("""
    from collections import namedtuple
    namedtuple('Client', 'value')
    """)
    with _unresolved_namedtuple_factory(factory):
        inferred = next(node.infer())
    assert isinstance(inferred, nodes.ClassDef)
    assert list(inferred.instance_attrs) == ["value"]
    assert inferred.getattr("_replace")


@pytest.mark.parametrize(
    "factory", [None, util.Uninferable], ids=["none", "uninferable"]
)
def test_typing_namedtuple_unresolved_factory_keeps_fields(factory) -> None:
    node = builder.extract_node("""
    import typing

    class Client(typing.NamedTuple):
        value: int

    Client
    """)
    with _unresolved_namedtuple_factory(factory):
        inferred = next(node.infer())
    assert isinstance(inferred, nodes.ClassDef)
    assert inferred.name == "Client"
    assert list(inferred.instance_attrs) == ["value"]
    assert inferred.getattr("_replace")

    def test_namedtuple_getitem_and_slicing(self) -> None:
        """Indexing and slicing namedtuple / NamedTuple instances infers arguments.

        https://github.com/pylint-dev/astroid/issues/182
        """
        vals, slices, errors = builder.extract_node("""
        from collections import namedtuple
        from typing import NamedTuple
        class Idx:
            def __index__(self): return 1
        T = namedtuple('Triple', 'a b c'); c = T(1, 2, 3)
        ua, ub, _ = T(5, 6, 7)
        P = namedtuple('P', 'x y', defaults=(2,))
        class TP(NamedTuple):
            x: int; y: str
        class TPD(NamedTuple):
            x: int; y: str = 'two'; z: int | None = None
        Empty = namedtuple('Empty', '')
        (c[0], c[-1], c[Idx()], T(c=3, a=1, b=2)[0], T(1, b=2, c=3)[2],  #@
         T(*(10, 20, 30))[0], T(**{'a': 30, 'b': 40, 'c': 50})[1], ua, ub,
         namedtuple('R', 'a def', rename=True)(7, 8)[1], P(1)[0], P(1)[1], P(1, 3)[1],
         namedtuple('PN', 'x y', defaults=None)(1, 2)[1],
         namedtuple('PB', 'x y', defaults=(1, 2, 3))(4, 5)[0],
         TP(1, 'two')[0], TP(1, 'two')[1], TPD(1)[0], TPD(1)[1], TPD(1)[2],
         NamedTuple('FP', [('x', int), ('y', str)])(1, 'two')[1])
        (c[0:2], c[::-1], c[3:3], Empty()[:]) #@
        (c[5], c["a"], Empty()[0]) #@
        """)
        expected = (1, 3, 2, 1, 3, 10, 40, 5, 6, 8, 1, 2, 3, 2, 4)
        expected += (1, "two", 1, "two", None, "two")
        for node, exp in zip(vals.elts, expected, strict=True):
            res = next(node.infer())
            assert isinstance(res, nodes.Const) and res.value == exp
        for node, exp in zip(slices.elts, ([1, 2], [3, 2, 1], [], []), strict=True):
            res = next(node.infer())
            assert isinstance(res, nodes.Tuple) and [e.value for e in res.elts] == exp
        for bad in errors.elts:
            with pytest.raises(InferenceError):
                next(bad.infer())

    def test_namedtuple_getitem_factory_and_context(self) -> None:
        p_ref, p_slice, s_ref, vals, unks = builder.extract_node("""
        from collections import namedtuple
        from typing import NamedTuple
        Point = namedtuple('Point', 'x y')
        def make(a=100, b=200): return Point(a, b)
        p, s = make(1, 2), make(unknown, 9)[0:1]
        v = 1 if cond else 2
        DEF = 10 if cond else 20
        PointDef = namedtuple('PointDef', 'x y', defaults=(DEF,))
        def make_def(a=100): return PointDef(a)
        b = Point(10, 20) if cond else Point(30, 40)
        class TPoint(NamedTuple):
            x: int; y: str
            def first(self): return self[0]
        x = make(x, 1)[0]
        p #@
        p[0:1] #@
        s #@
        (p[0], p[1], make()[0], make(unknown, 9)[1], make_def(unknown)[1],  #@
         make_def(unknown)[0:2][1], b[0], TPoint(42, 'x').first(),
         make(make(11, 22), 33)[0][0])
        (make(unknown, 9)[0], s[0], make(v, 9)[0], make_def(unknown)[0], x) #@
        """)
        ctx = InferenceContext()
        inferred_p = list(p_ref.infer(ctx))
        assert len(inferred_p) == 1
        ctx.nodes_inferred = ctx.max_inferred + 1
        for _ in range(InferenceContext.max_inferred + 5):
            assert next(vals.elts[0].infer()).value == 1
        assert inferred_p[0].getitem(nodes.Const(0)).value == 1
        sl = next(p_slice.infer())
        assert isinstance(sl, nodes.Tuple) and [e.value for e in sl.elts] == [1]
        unk_sl = next(s_ref.infer())
        assert isinstance(unk_sl, nodes.Tuple) and unk_sl.elts == [util.Uninferable]
        exp_vals = ([1], [2], [100], [9], [10, 20], [10, 20], [10, 30], [42], [11])
        for node, exp in zip(vals.elts, exp_vals, strict=True):
            assert [res.value for res in node.infer()] == exp
        for node in unks.elts:
            assert list(node.infer()) == [util.Uninferable]

    def test_namedtuple_getitem_subclasses_overrides_and_errors(self) -> None:
        vals, replaced, cls_node, insts, bad_calls = builder.extract_node("""
        from collections import namedtuple
        from typing import NamedTuple
        class Sub1(namedtuple('Base', 'a b')): pass
        class Point(NamedTuple):
            x: int; y: str
        class Sub2(Point): pass
        class Custom(NamedTuple):
            x: int; y: str
            def __getitem__(self, i): return 'custom'
        class SubNew(Point):
            def __new__(cls, x): return super().__new__(cls, x, 'fixed')
        class _tuple_new(NamedTuple):
            a: int
            def custom(self): return 42
        p2 = Point(1, 'two')._replace(x=10)
        f = namedtuple('Pair', 'a b')
        class Plain: pass
        class FromUnknown(UnknownBase): pass
        class BadMro(int, int): pass
        (Sub1(1, 2)[0], Sub2(1, 'two')[1], Custom(1, 'two')[0],  #@
         _tuple_new(1)._replace(a=2).custom())
        p2 #@
        f #@
        (Plain(), FromUnknown(), BadMro()) #@
        (SubNew(1)[0], p2[0], f(1)[0], f(1, 2, 3)[0],  #@
         f(1, z=2)[0], f(1, a=2)[0], f(*unknown)[0], f(**unknown)[0])
        """)
        for node, exp in zip(vals.elts, (1, "two", "custom", 42), strict=True):
            assert next(node.infer()).value == exp
        rep = next(replaced.infer())
        assert isinstance(rep, bases.Instance) and rep.name == "Point"
        cls = next(cls_node.infer())
        assert isinstance(cls, nodes.ClassDef)
        for ctx in (None, InferenceContext()):
            assert isinstance(next(cls.infer_call_result(None, ctx)), bases.Instance)
        for inst_node in insts.elts:
            assert isinstance(next(inst_node.infer()), bases.Instance)
        for bad_call in bad_calls.elts:
            with pytest.raises(InferenceError):
                next(bad_call.infer())
