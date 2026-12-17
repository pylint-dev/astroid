# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

from __future__ import annotations

import unittest

import astroid
from astroid import exceptions, nodes

try:
    import attr  # type: ignore[import]  # pylint: disable=unused-import

    HAS_ATTR = True
except ImportError:
    HAS_ATTR = False


@unittest.skipUnless(HAS_ATTR, "These tests require the attr library")
class AttrsTest(unittest.TestCase):
    def test_attr_transform(self) -> None:
        module = astroid.parse("""
        import attr
        from attr import attrs, attrib, field

        @attr.s
        class Foo:

            d = attr.ib(attr.Factory(dict))

        f = Foo()
        f.d['answer'] = 42

        @attr.s(slots=True)
        class Bar:
            d = attr.ib(attr.Factory(dict))

        g = Bar()
        g.d['answer'] = 42

        @attrs
        class Bah:
            d = attrib(attr.Factory(dict))

        h = Bah()
        h.d['answer'] = 42

        @attr.attrs
        class Bai:
            d = attr.attrib(attr.Factory(dict))

        i = Bai()
        i.d['answer'] = 42

        @attr.define
        class Spam:
            d = field(default=attr.Factory(dict))

        j = Spam(d=1)
        j.d['answer'] = 42

        @attr.mutable
        class Eggs:
            d = attr.field(default=attr.Factory(dict))

        k = Eggs(d=1)
        k.d['answer'] = 42

        @attr.frozen
        class Eggs:
            d = attr.field(default=attr.Factory(dict))

        l = Eggs(d=1)
        l.d['answer'] = 42

        @attr.attrs(auto_attribs=True)
        class Eggs:
            d: int = attr.Factory(lambda: 3)

        m = Eggs(d=1)
        """)

        for name in ("f", "g", "h", "i", "j", "k", "l", "m"):
            should_be_unknown = next(module.getattr(name)[0].infer()).getattr("d")[0]
            self.assertIsInstance(should_be_unknown, nodes.Unknown)

    def test_attrs_transform(self) -> None:
        """Test brain for decorators of the 'attrs' package.

        Package added support for 'attrs' alongside 'attr' in v21.3.0.
        See: https://github.com/python-attrs/attrs/releases/tag/21.3.0
        """
        module = astroid.parse("""
        import attrs
        from attrs import Factory, field, mutable, frozen, define
        from attrs import mutable as my_mutable
        from attrs import Factory as MyFactory

        @attrs.define
        class Foo:

            d = attrs.field(attrs.Factory(dict))

        f = Foo()
        f.d['answer'] = 42

        @attrs.define(slots=True)
        class Bar:
            d = field(attrs.Factory(dict))

        g = Bar()
        g.d['answer'] = 42

        @attrs.mutable
        class Bah:
            d = field(attrs.Factory(dict))

        h = Bah()
        h.d['answer'] = 42

        @attrs.frozen
        class Bai:
            d = attrs.field(attrs.Factory(dict))

        i = Bai()
        i.d['answer'] = 42

        @attrs.define
        class Spam:
            d = field(default=attrs.Factory(dict))

        j = Spam(d=1)
        j.d['answer'] = 42

        @attrs.mutable
        class Eggs:
            d = attrs.field(default=attrs.Factory(dict))

        k = Eggs(d=1)
        k.d['answer'] = 42

        @attrs.frozen
        class Eggs:
            d = attrs.field(default=attrs.Factory(dict))

        l = Eggs(d=1)
        l.d['answer'] = 42


        @frozen
        class Legs:
            d = attrs.field(default=attrs.Factory(dict))

        @attrs.define
        class Ham:
            d: dict = attrs.Factory(dict)

        m = Ham()
        m.d['answer'] = 42

        @define
        class Jam:
            d: dict = Factory(dict)

        n = Jam()
        n.d['answer'] = 42

        @define
        class Yam:
            d: dict = MyFactory(dict)

        o = Yam()
        o.d['answer'] = 42
        """)

        for name in ("f", "g", "h", "i", "j", "k", "l", "m", "n", "o"):
            should_be_unknown = next(module.getattr(name)[0].infer()).getattr("d")[0]
            self.assertIsInstance(should_be_unknown, nodes.Unknown, name)

    def test_attrs_other_factory_is_not_a_default(self) -> None:
        """A call is not an attrs default because of its name.

        ``Factory`` is a class of the user here, and ``make_basket`` is a
        function: the attributes keep the value that they are given.
        """
        module = astroid.parse("""
        import attrs

        class Factory:
            pass

        def make_basket():
            return []

        @attrs.define
        class Fruit:
            apple: Factory = Factory()
            banana: list = make_basket()
        """)
        fruit = module["Fruit"]
        for name in ("apple", "banana"):
            self.assertNotIsInstance(fruit.getattr(name)[0], nodes.Unknown, name)
            self.assertNotIn(name, fruit.instance_attrs)

    def test_special_attributes(self) -> None:
        """Make sure special attrs attributes exist"""

        code = """
        import attr

        @attr.s
        class Foo:
            pass
        Foo()
        """
        foo_inst = next(astroid.extract_node(code).infer())
        [attr_node] = foo_inst.getattr("__attrs_attrs__")
        # Prevents https://github.com/pylint-dev/pylint/issues/1884
        assert isinstance(attr_node, nodes.Unknown)

    def test_dont_consider_assignments_but_without_attrs(self) -> None:
        code = """
        import attr

        class Cls: pass
        @attr.s
        class Foo:
            temp = Cls()
            temp.prop = 5
            bar_thing = attr.ib(default=temp)
        Foo()
        """
        next(astroid.extract_node(code).infer())

    def test_attrs_with_annotation(self) -> None:
        code = """
        import attr

        @attr.s
        class Foo:
            bar: int = attr.ib(default=5)
        Foo()
        """
        should_be_unknown = next(astroid.extract_node(code).infer()).getattr("bar")[0]
        self.assertIsInstance(should_be_unknown, nodes.Unknown)

    def test_attr_with_only_annotation_fails(self) -> None:
        code = """
        import attr

        @attr.s
        class Foo:
            bar: int
        Foo()
        """
        with self.assertRaises(exceptions.AttributeInferenceError):
            next(astroid.extract_node(code).infer()).getattr("bar")

    def test_attr_s_with_auto_attribs_and_only_annotation_works(self) -> None:
        for decorator in ("attr.s", "attr.attributes"):
            code = f"""
            from typing import Callable
            import attr

            def function(value):
                return value

            @{decorator}(auto_attribs=True, frozen=True)
            class Foo:
                bar: int
                baz: str = "hello"
                outsourced: Callable = function
                not_a_field = function
            Foo(1)
            """
            with self.subTest(decorator=decorator):
                klass = next(astroid.extract_node(code).infer())
                for attr_name in ("bar", "baz", "outsourced"):
                    should_be_unknown = klass.getattr(attr_name)[0]
                    self.assertIsInstance(should_be_unknown, nodes.Unknown)
                self.assertIsInstance(klass.getattr("not_a_field")[0], nodes.AssignName)

    def test_auto_attribs_needs_true_on_an_attrs_decorator(self) -> None:
        cases = {
            "auto_attribs=False": """
                import attr

                @attr.s(auto_attribs=False)
                class Foo:
                    bar: int = 1
                Foo()
                """,
            "non-attrs decorator": """
                import attr

                def register(**kwargs):
                    return lambda cls: cls

                @register(auto_attribs=True)
                @attr.s
                class Foo:
                    bar: int = 1
                Foo()
                """,
        }
        for name, code in cases.items():
            with self.subTest(name=name):
                attribute = next(astroid.extract_node(code).infer()).getattr("bar")[0]
                self.assertIsInstance(attribute, nodes.AssignName)

    def test_attrs_with_only_annotation_works(self) -> None:
        code = """
        import attrs

        @attrs.define
        class Foo:
            bar: int
            baz: str = "hello"
        Foo(1)
        """
        for attr_name in ("bar", "baz"):
            should_be_unknown = next(astroid.extract_node(code).infer()).getattr(
                attr_name
            )[0]
            self.assertIsInstance(should_be_unknown, nodes.Unknown)

    def test_attrs_with_class_var_annotation(self) -> None:
        cases = {
            "with-subscript": """
                import attrs
                from typing import ClassVar

                @attrs.define
                class Foo:
                    bar: ClassVar[int] = 1
                Foo()
            """,
            "no-subscript": """
                import attrs
                from typing import ClassVar

                @attrs.define
                class Foo:
                    bar: ClassVar = 1
                Foo()
            """,
        }

        for name, code in cases.items():
            with self.subTest(case=name):
                instance = next(astroid.extract_node(code).infer())
                self.assertIsInstance(instance.getattr("bar")[0], nodes.AssignName)
                self.assertNotIn("bar", instance.instance_attrs)

    def test_attrs_without_class_var_annotation(self) -> None:
        cases = {
            "wrong-name": """
                import attrs
                from typing import Final

                @attrs.define
                class Foo:
                    bar: Final[int] = 1
                Foo()
            """,
            "classvar-not-outermost": """
                import attrs
                from typing import ClassVar

                @attrs.define
                class Foo:
                    bar: list[ClassVar[int]] = []
                Foo()
            """,
        }

        for name, code in cases.items():
            with self.subTest(case=name):
                instance = next(astroid.extract_node(code).infer())
                self.assertIsInstance(instance.getattr("bar")[0], nodes.Unknown)
                self.assertIn("bar", instance.instance_attrs)
