# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

from __future__ import annotations

import datetime
import types
import unittest

import pytest

import astroid
from astroid import bases, builder, nodes, objects, util
from astroid.exceptions import InferenceError
from astroid.manager import AstroidManager


class EnumBrainTest(unittest.TestCase):
    def test_enum_predicate_does_not_raise_for_extension_class(self) -> None:
        """Classes introspected from extensions can have an unresolvable base.

        Regression test for pylint-dev/pylint#11179.
        """
        module_name = "extension_module"
        module = types.ModuleType(module_name)
        module.datetime = datetime
        extension_class = type("ExtensionClass", (datetime.datetime,), {})
        extension_class.__module__ = module_name
        module.ExtensionClass = extension_class

        builder.AstroidBuilder(AstroidManager()).module_build(module, module_name)

    def test_simple_enum(self) -> None:
        module = builder.parse("""
        import enum

        class MyEnum(enum.Enum):
            one = "one"
            two = "two"

            def mymethod(self, x):
                return 5

        """)

        enumeration = next(module["MyEnum"].infer())
        one = enumeration["one"]
        self.assertEqual(one.pytype(), ".MyEnum.one")

        for propname in ("name", "value"):
            prop = next(iter(one.getattr(propname)))
            self.assertIn("builtins.property", prop.decoratornames())

        meth = one.getattr("mymethod")[0]
        self.assertIsInstance(meth, nodes.FunctionDef)

    def test_looks_like_enum_false_positive(self) -> None:
        # Test that a class named Enumeration is not considered a builtin enum.
        module = builder.parse("""
        class Enumeration(object):
            def __init__(self, name, enum_list):
                pass
            test = 42
        """)
        enumeration = module["Enumeration"]
        test = next(enumeration.igetattr("test"))
        self.assertEqual(test.value, 42)

    def test_user_enum_false_positive(self) -> None:
        # Test that a user-defined class named Enum is not considered a builtin enum.
        ast_node = astroid.extract_node("""
        class Enum:
            pass

        class Color(Enum):
            red = 1

        Color.red #@
        """)
        assert isinstance(ast_node, nodes.NodeNG)
        inferred = ast_node.inferred()
        self.assertEqual(len(inferred), 1)
        self.assertIsInstance(inferred[0], nodes.Const)
        self.assertEqual(inferred[0].value, 1)

    def test_ignores_with_nodes_from_body_of_enum(self) -> None:
        code = """
        import enum

        class Error(enum.Enum):
            Foo = "foo"
            Bar = "bar"
            with "error" as err:
                pass
        """
        node = builder.extract_node(code)
        inferred = next(node.infer())
        assert "err" in inferred.locals
        assert len(inferred.locals["err"]) == 1

    def test_enum_multiple_base_classes(self) -> None:
        module = builder.parse("""
        import enum

        class Mixin:
            pass

        class MyEnum(Mixin, enum.Enum):
            one = 1
        """)
        enumeration = next(module["MyEnum"].infer())
        one = enumeration["one"]

        clazz = one.getattr("__class__")[0]
        self.assertTrue(
            clazz.is_subtype_of(".Mixin"),
            "Enum instance should share base classes with generating class",
        )

    def test_int_enum(self) -> None:
        module = builder.parse("""
        import enum

        class MyEnum(enum.IntEnum):
            one = 1
        """)

        enumeration = next(module["MyEnum"].infer())
        one = enumeration["one"]

        clazz = one.getattr("__class__")[0]
        self.assertTrue(
            clazz.is_subtype_of("builtins.int"),
            "IntEnum based enums should be a subtype of int",
        )

    def test_enum_func_form_is_class_not_instance(self) -> None:
        cls, instance = builder.extract_node("""
        from enum import Enum
        f = Enum('Audience', ['a', 'b', 'c'])
        f #@
        f(1) #@
        """)
        inferred_cls = next(cls.infer())
        self.assertIsInstance(inferred_cls, bases.Instance)
        inferred_instance = next(instance.infer())
        self.assertIsInstance(inferred_instance, bases.Instance)
        self.assertIsInstance(next(inferred_instance.igetattr("name")), nodes.Const)
        self.assertIsInstance(next(inferred_instance.igetattr("value")), nodes.Const)

    def test_enum_func_form_iterable(self) -> None:
        instance = builder.extract_node("""
        from enum import Enum
        Animal = Enum('Animal', 'ant bee cat dog')
        Animal
        """)
        inferred = next(instance.infer())
        self.assertIsInstance(inferred, astroid.Instance)
        self.assertTrue(inferred.getattr("__iter__"))

    def test_enum_func_form_subscriptable(self) -> None:
        instance, name = builder.extract_node("""
        from enum import Enum
        Animal = Enum('Animal', 'ant bee cat dog')
        Animal['ant'] #@
        Animal['ant'].name #@
        """)
        instance = next(instance.infer())
        self.assertIsInstance(instance, astroid.Instance)

        inferred = next(name.infer())
        self.assertIsInstance(inferred, nodes.Const)

    def test_enum_func_form_has_dunder_members(self) -> None:
        instance = builder.extract_node("""
        from enum import Enum
        Animal = Enum('Animal', 'ant bee cat dog')
        for i in Animal.__members__:
            i #@
        """)
        instance = next(instance.infer())
        self.assertIsInstance(instance, nodes.Const)
        self.assertIsInstance(instance.value, str)

    def test_enum_func_form_non_string_attribute_no_crash(self) -> None:
        """A functional Enum with a non-string member name is invalid.

        Regression test for https://github.com/pylint-dev/astroid/issues/3068
        """
        node = builder.extract_node("""
        from enum import Enum
        Enum("e", (1,))  #@
        """)
        # Inference must not raise ``TypeError``; it falls back to default.
        assert next(node.infer()) is util.Uninferable

    def test_enum_func_form_non_string_class_name_no_crash(self) -> None:
        """A functional Enum with a non-string class name is invalid."""
        node = builder.extract_node("""
        from enum import Enum
        Enum(1, "")  #@
        """)
        # Inference must not create a class with a non-string name.
        assert next(node.infer()) is util.Uninferable

    def test_enum_func_form_bytes_field_names_no_crash(self) -> None:
        """A functional Enum whose field names are bytes is invalid.

        Regression test for https://github.com/pylint-dev/astroid/issues/3189
        """
        node = builder.extract_node("""
        from enum import Enum
        Enum("", b"")  #@
        """)
        # Inference must not raise ``TypeError``; it falls back to default.
        assert next(node.infer()) is util.Uninferable

    def test_enum_func_form_empty_tuple_member_no_crash(self) -> None:
        """A functional Enum member given as an empty tuple is invalid.

        Reading the member name via ``const.elts[0]`` used to raise an
        uncaught ``IndexError``.
        """
        node = builder.extract_node("""
        from enum import Enum
        Enum("E", [()])  #@
        """)
        assert next(node.infer()) is util.Uninferable

    def test_infer_enum_value_as_the_right_type(self) -> None:
        string_value, int_value = builder.extract_node("""
        from enum import Enum
        class A(Enum):
            a = 'a'
            b = 1
        A.a.value #@
        A.b.value #@
        """)
        inferred_string = string_value.inferred()
        assert any(
            isinstance(elem, nodes.Const) and elem.value == "a"
            for elem in inferred_string
        )

        inferred_int = int_value.inferred()
        assert any(
            isinstance(elem, nodes.Const) and elem.value == 1 for elem in inferred_int
        )

    def test_mingled_single_and_double_quotes_does_not_crash(self) -> None:
        node = builder.extract_node("""
        from enum import Enum
        class A(Enum):
            a = 'x"y"'
        A.a.value #@
        """)
        inferred_string = next(node.infer())
        assert inferred_string.value == 'x"y"'

    def test_special_characters_does_not_crash(self) -> None:
        node = builder.extract_node("""
        import enum
        class Example(enum.Enum):
            NULL = '\\N{NULL}'
        Example.NULL.value
        """)
        inferred_string = next(node.infer())
        assert inferred_string.value == "\N{NULL}"

    def test_dont_crash_on_for_loops_in_body(self) -> None:
        node = builder.extract_node("""

        class Commands(IntEnum):
            _ignore_ = 'Commands index'
            _init_ = 'value string'

            BEL = 0x07, 'Bell'
            Commands = vars()
            for index in range(4):
                Commands[f'DC{index + 1}'] = 0x11 + index, f'Device Control {index + 1}'

        Commands
        """)
        inferred = next(node.infer())
        assert isinstance(inferred, nodes.ClassDef)

    def test_enum_tuple_list_values(self) -> None:
        tuple_node, list_node = builder.extract_node("""
        import enum

        class MyEnum(enum.Enum):
            a = (1, 2)
            b = [2, 4]
        MyEnum.a.value #@
        MyEnum.b.value #@
        """)
        inferred_tuple_node = next(tuple_node.infer())
        inferred_list_node = next(list_node.infer())
        assert isinstance(inferred_tuple_node, nodes.Tuple)
        assert isinstance(inferred_list_node, nodes.List)
        assert inferred_tuple_node.as_string() == "(1, 2)"
        assert inferred_list_node.as_string() == "[2, 4]"

    def test_enum_starred_is_skipped(self) -> None:
        code = """
        from enum import Enum
        class ContentType(Enum):
            TEXT, PHOTO, VIDEO, GIF, YOUTUBE, *_ = [1, 2, 3, 4, 5, 6]
        ContentType.TEXT #@
        """
        node = astroid.extract_node(code)
        next(node.infer())

    def test_enum_name_is_str_on_self(self) -> None:
        code = """
        from enum import Enum
        class TestEnum(Enum):
            def func(self):
                self.name #@
                self.value #@
        TestEnum.name #@
        TestEnum.value #@
        """
        i_name, i_value, c_name, c_value = astroid.extract_node(code)

        # <instance>.name should be a string, <class>.name should be a property (that
        # forwards the lookup to __getattr__)
        inferred = next(i_name.infer())
        assert isinstance(inferred, nodes.Const)
        assert inferred.pytype() == "builtins.str"
        inferred = next(c_name.infer())
        assert isinstance(inferred, objects.Property)

        # Inferring .value should not raise InferenceError. It is probably Uninferable
        # but we don't particularly care
        next(i_value.infer())
        next(c_value.infer())

    def test_enum_sunder_name_and_value_on_self(self) -> None:
        """The ``_name_`` and ``_value_`` attributes exist on an arbitrary member."""
        name, value = builder.extract_node("""
        from enum import Enum
        class Color(Enum):
            RED = 1
            def method(self):
                self._name_ #@
                self._value_ #@
        """)
        inferred_name = name.inferred()
        assert len(inferred_name) == 1
        assert inferred_name[0].pytype() == "builtins.str"
        assert value.inferred() == [util.Uninferable]

    def test_enum_sunder_value_with_augmented_assignment(self) -> None:
        """An augmented assignment uses ``_value_``, it does not define it."""
        node = builder.extract_node("""
        from enum import Enum
        class Color(Enum): #@
            RED = 1
            def method(self):
                self._value_ += 1
        """)
        assert "_value_" in node.instance_attrs
        assert "_value_" in node.locals

    def test_enum_sunder_value_defined_in_mixin_is_kept(self) -> None:
        """A definition of ``_value_`` in a mixin is not replaced."""
        value = builder.extract_node("""
        from enum import Enum
        class Mixin:
            @property
            def _value_(self):
                return 5
        class Color(Mixin, Enum):
            RED = 1
            def method(self):
                self._value_ #@
        """)
        assert [node.value for node in value.inferred()] == [5]

    def test_enum_sunder_value_annotation_is_not_a_definition(self) -> None:
        """An annotation of ``_value_`` declares its type, it is not a member."""
        base_value, value = builder.extract_node("""
        from enum import Enum
        class Base(Enum):
            _value_: int
            def base_method(self):
                self._value_ #@
        class Color(Base):
            RED = 1
            def method(self):
                self._value_ #@
        """)
        assert base_value.inferred() == [util.Uninferable]
        assert value.inferred() == [util.Uninferable]

    def test_enum_name_property_has_docstring(self) -> None:
        code = """
        from enum import Enum
        class EmptyEnum(Enum): #@
            ...
        """
        node = astroid.extract_node(code)
        name_property = next(node.mymethods())

        assert name_property.name == "name"
        assert name_property.doc_node is not None

    def test_enum_name_and_value_members_override_dynamicclassattr(self) -> None:
        code = """
        from enum import Enum
        class TrickyEnum(Enum):
            name = 1
            value = 2

            def func(self):
                self.name #@
                self.value #@
        TrickyEnum.name #@
        TrickyEnum.value #@
        """
        i_name, i_value, c_name, c_value = astroid.extract_node(code)

        # All of these cases should be inferred as enum members
        inferred = next(i_name.infer())
        assert isinstance(inferred, bases.Instance)
        assert inferred.pytype() == ".TrickyEnum.name"
        inferred = next(c_name.infer())
        assert isinstance(inferred, bases.Instance)
        assert inferred.pytype() == ".TrickyEnum.name"
        inferred = next(i_value.infer())
        assert isinstance(inferred, bases.Instance)
        assert inferred.pytype() == ".TrickyEnum.value"
        inferred = next(c_value.infer())
        assert isinstance(inferred, bases.Instance)
        assert inferred.pytype() == ".TrickyEnum.value"

    def test_enum_subclass_member_name(self) -> None:
        ast_node = astroid.extract_node("""
        from enum import Enum

        class EnumSubclass(Enum):
            pass

        class Color(EnumSubclass):
            red = 1

        Color.red.name #@
        """)
        assert isinstance(ast_node, nodes.NodeNG)
        inferred = ast_node.inferred()
        self.assertEqual(len(inferred), 1)
        self.assertIsInstance(inferred[0], nodes.Const)
        self.assertEqual(inferred[0].value, "red")

    def test_enum_subclass_member_value(self) -> None:
        ast_node = astroid.extract_node("""
        from enum import Enum

        class EnumSubclass(Enum):
            pass

        class Color(EnumSubclass):
            red = 1

        Color.red.value #@
        """)
        assert isinstance(ast_node, nodes.NodeNG)
        inferred = ast_node.inferred()
        self.assertEqual(len(inferred), 1)
        self.assertIsInstance(inferred[0], nodes.Const)
        self.assertEqual(inferred[0].value, 1)

    def test_enum_subclass_member_method(self) -> None:
        # See Pylint issue #2626
        ast_node = astroid.extract_node("""
        from enum import Enum

        class EnumSubclass(Enum):
            def hello_pylint(self) -> str:
                return self.name

        class Color(EnumSubclass):
            red = 1

        Color.red.hello_pylint()  #@
        """)
        assert isinstance(ast_node, nodes.NodeNG)
        inferred = ast_node.inferred()
        self.assertEqual(len(inferred), 1)
        self.assertIsInstance(inferred[0], nodes.Const)
        self.assertEqual(inferred[0].value, "red")

    def test_enum_subclass_different_modules(self) -> None:
        # See Pylint issue #2626
        astroid.extract_node(
            """
        from enum import Enum

        class EnumSubclass(Enum):
            pass
        """,
            "a",
        )
        ast_node = astroid.extract_node("""
        from a import EnumSubclass

        class Color(EnumSubclass):
            red = 1

        Color.red.value #@
        """)
        assert isinstance(ast_node, nodes.NodeNG)
        inferred = ast_node.inferred()
        self.assertEqual(len(inferred), 1)
        self.assertIsInstance(inferred[0], nodes.Const)
        self.assertEqual(inferred[0].value, 1)

    def test_members_member_ignored(self) -> None:
        ast_node = builder.extract_node("""
        from enum import Enum
        class Animal(Enum):
            a = 1
            __members__ = {}
        Animal.__members__ #@
        """)

        inferred = next(ast_node.infer())
        self.assertIsInstance(inferred, nodes.Dict)
        self.assertTrue(inferred.locals)

    def test_enum_as_renamed_import(self) -> None:
        """Originally reported in https://github.com/pylint-dev/pylint/issues/5776."""
        ast_node: nodes.Attribute = builder.extract_node("""
        from enum import Enum as PyEnum
        class MyEnum(PyEnum):
            ENUM_KEY = "enum_value"
        MyEnum.ENUM_KEY
        """)
        inferred = next(ast_node.infer())
        assert isinstance(inferred, bases.Instance)
        assert inferred._proxied.name == "ENUM_KEY"

    def test_class_named_enum(self) -> None:
        """Test that the user-defined class named `Enum` is not inferred as `enum.Enum`"""
        astroid.extract_node(
            """
        class Enum:
            def __init__(self, one, two):
                self.one = one
                self.two = two
            def pear(self):
                ...
        """,
            "module_with_class_named_enum",
        )

        attribute_nodes = astroid.extract_node("""
        import module_with_class_named_enum
        module_with_class_named_enum.Enum("apple", "orange") #@
        typo_module_with_class_named_enum.Enum("apple", "orange") #@
        """)

        name_nodes = astroid.extract_node("""
        from module_with_class_named_enum import Enum
        Enum("apple", "orange") #@
        TypoEnum("apple", "orange") #@
        """)

        # Test that both of the successfully inferred `Name` & `Attribute`
        # nodes refer to the user-defined Enum class.
        for inferred in (attribute_nodes[0].inferred()[0], name_nodes[0].inferred()[0]):
            assert isinstance(inferred, astroid.Instance)
            assert inferred.name == "Enum"
            assert inferred.qname() == "module_with_class_named_enum.Enum"
            assert "pear" in inferred.locals

        # Test that an `InferenceError` is raised when an attempt is made to
        # infer a `Name` or `Attribute` node & they cannot be found.
        for node in (attribute_nodes[1], name_nodes[1]):
            with pytest.raises(InferenceError):
                node.inferred()

    def test_enum_members_uppercase_only(self) -> None:
        """Originally reported in https://github.com/pylint-dev/pylint/issues/7402.
        ``nodes.AnnAssign`` nodes with no assigned values do not appear inside ``__members__``.

        Test that only enum members `MARS` and `radius` appear in the `__members__` container while
        the attribute `mass` does not.
        """
        enum_class = astroid.extract_node("""
        from enum import Enum
        class Planet(Enum): #@
            MARS = (1, 2)
            radius: int = 1
            mass: int

            def __init__(self, mass, radius):
                self.mass = mass
                self.radius = radius

        Planet.MARS.value
        """)
        enum_members = next(enum_class.igetattr("__members__"))
        assert len(enum_members.items) == 2
        mars, radius = enum_members.items
        assert mars[1].name == "MARS"
        assert radius[1].name == "radius"

    def test_local_enum_child_class_inference(self) -> None:
        """Originally reported in https://github.com/pylint-dev/pylint/issues/8897

        Test that a user-defined enum class is inferred when it subclasses
        another user-defined enum class.
        """
        enum_class_node, enum_member_value_node = astroid.extract_node("""
        from enum import StrEnum

        class Color(StrEnum): #@
            RED = "red"


        Color.RED.value #@
        """)
        assert "RED" in enum_class_node.locals

        enum_members = enum_class_node.locals["__members__"][0].items
        assert len(enum_members) == 1
        _, name = enum_members[0]
        assert name.name == "RED"

        inferred_enum_member_value_node = next(enum_member_value_node.infer())
        assert inferred_enum_member_value_node.value == "red"

    def test_enum_with_ignore(self) -> None:
        """Exclude ``_ignore_`` from the ``__members__`` container
        Originally reported in https://github.com/pylint-dev/pylint/issues/9015
        """

        ast_node: nodes.Attribute = builder.extract_node("""
        import enum


        class MyEnum(enum.Enum):
            FOO = enum.auto()
            BAR = enum.auto()
            _ignore_ = ["BAZ"]
            BAZ = 42
        MyEnum.__members__
        """)
        inferred = next(ast_node.infer())
        members_names = [const_node.value for const_node, name_obj in inferred.items]
        assert members_names == ["FOO", "BAR", "BAZ"]

    def test_enum_sunder_names(self) -> None:
        """Test that both `_name_` and `_value_` sunder names exist"""

        sunder_name, sunder_value = builder.extract_node("""
        import enum


        class MyEnum(enum.Enum):
            APPLE = 42
        MyEnum.APPLE._name_ #@
        MyEnum.APPLE._value_ #@
        """)
        inferred_name = next(sunder_name.infer())
        assert inferred_name.value == "APPLE"

        inferred_value = next(sunder_value.infer())
        assert inferred_value.value == 42

    def test_enum_duplicate_bases_no_crash(self) -> None:
        """An enum class with duplicate bases has no resolvable MRO.

        Regression test for https://github.com/pylint-dev/astroid/issues/3065
        """
        node = builder.extract_node("""
        import enum

        class C(enum.Enum, enum.Enum):  #@
            pass
        """)
        # Inference must not raise ``DuplicateBasesError``.
        inferred = next(node.infer())
        assert isinstance(inferred, nodes.ClassDef)

    def test_enum_oversized_integer_member(self) -> None:
        """An int member past ``sys.get_int_max_str_digits()`` is still mocked.

        A hexadecimal literal is accepted by the tokenizer, but rendering its
        value back in decimal used to make the enum transform raise ``ValueError``.
        """
        oversized = "0x" + "f" * 4000
        big_value, small_value = builder.extract_node(f"""
        import enum

        class Flags(enum.IntFlag):
            A = {oversized}
            B = 2

        Flags.A.value  #@
        Flags.B.value  #@
        """)
        inferred = next(big_value.infer())
        assert isinstance(inferred, nodes.Const)
        assert inferred.value == int(oversized, 16)
        inferred = next(small_value.infer())
        assert isinstance(inferred, nodes.Const)
        assert inferred.value == 2

    def test_dataclass_enum_exposes_members(self) -> None:
        """Regression test for https://github.com/pylint-dev/astroid/issues/2317.

        A class decorated with ``@dataclass`` that also inherits from ``Enum``
        must still expose ``__members__`` (the dataclass transform should not
        strip the enum metaclass attributes).
        """
        ast_node = builder.extract_node("""
        from dataclasses import dataclass
        from enum import Enum


        @dataclass
        class Something(str, Enum):
            A = "a"
            B = "b"

        Something.__members__  #@
        """)
        inferred = next(ast_node.infer())
        assert isinstance(inferred, nodes.Dict)
        member_names = [key.value for key, _ in inferred.items]
        assert member_names == ["A", "B"]

    def test_enum_chained_assignment_attribute_target_no_crash(self) -> None:
        """A chained assignment whose target is an attribute names no member.

        Regression test for https://github.com/pylint-dev/astroid/issues/3257
        """
        node = builder.extract_node("""
        import enum

        class C(enum.Enum):  #@
            x = a.b = 1
        """)
        # ``a.b`` is an ``AssignAttr`` target with no ``name`` attribute.
        inferred = next(node.infer())
        assert isinstance(inferred, nodes.ClassDef)

    def test_enum_members_from_imports_in_class_body(self) -> None:
        """Names bound by an import in the class body are enum members.

        Regression test for https://github.com/pylint-dev/pylint/issues/10951
        """
        member, value, alias_value, module_member, members = builder.extract_node("""
        import enum

        class LogLevel(enum.IntEnum):
            from logging import (
                CRITICAL as CRITICAL_LEVEL,
                DEBUG,
            )

        class Modules(enum.Enum):
            import os.path
            import json as JSON

        LogLevel.DEBUG #@
        LogLevel.DEBUG.value #@
        LogLevel.CRITICAL_LEVEL.value #@
        Modules.JSON #@
        LogLevel.__members__ #@
        """)
        inferred_member = next(member.infer())
        assert isinstance(inferred_member, bases.Instance)
        assert inferred_member.pytype() == ".LogLevel.DEBUG"

        inferred_value = next(value.infer())
        assert isinstance(inferred_value, nodes.Const)
        assert inferred_value.value == 10

        inferred_alias_value = next(alias_value.infer())
        assert isinstance(inferred_alias_value, nodes.Const)
        assert inferred_alias_value.value == 50

        inferred_module_member = next(module_member.infer())
        assert isinstance(inferred_module_member, bases.Instance)
        assert inferred_module_member.pytype() == ".Modules.JSON"
        assert isinstance(next(inferred_module_member.igetattr("value")), nodes.Module)

        inferred_members = next(members.infer())
        assert [key.value for key, _ in inferred_members.items] == [
            "CRITICAL_LEVEL",
            "DEBUG",
        ]

    def test_enum_descriptor_imported_in_class_body_is_not_a_member(self) -> None:
        """A descriptor, such as a function or a class defining ``__get__``,
        is not a member, even when it is bound by an import.
        """
        function, call, members = builder.extract_node("""
        import enum

        class Color(enum.Enum):
            from os.path import join
            from functools import cached_property
            from collections import OrderedDict
            RED = 1

        Color.join #@
        Color.join("a", "b") #@
        Color.__members__ #@
        """)
        inferred_function = next(function.infer())
        assert isinstance(inferred_function, bases.UnboundMethod)
        assert inferred_function.name == "join"

        # Calling the member mock used to raise ``InferenceError``. What the
        # call infers to depends on the ``os.path.join`` of the Python version.
        assert list(call.infer())

        inferred_members = next(members.infer())
        assert {key.value for key, _ in inferred_members.items} == {
            "OrderedDict",
            "RED",
        }

    def test_dataclass_enum_members(self) -> None:
        """Dataclass transforms must not prevent Enum ``__members__`` inference
        when ``__init__`` generation is skipped.

        Regression test for https://github.com/pylint-dev/astroid/issues/2317.
        """
        module = builder.parse("""
        from dataclasses import dataclass
        from enum import Enum

        @dataclass
        class DefaultDataclassEnum(str, Enum):
            asd: str = "1"

        @dataclass(init=False)
        class InitFalseDataclassEnum(str, Enum):
            asd: str = "1"

        @dataclass
        class CustomInitDataclassEnum(str, Enum):
            asd: str = "1"

            def __init__(self, value: str) -> None:
                pass
        """)
        for name in (
            "DefaultDataclassEnum",
            "InitFalseDataclassEnum",
            "CustomInitDataclassEnum",
        ):
            enum_cls = module[name]
            assert enum_cls.is_dataclass
            assert "__members__" in enum_cls.locals

            members = next(enum_cls.getattr("__members__")[0].infer())
            assert isinstance(members, nodes.Dict)
            assert [k.value for k, _ in members.items] == ["asd"]

            value_node = next(enum_cls.getattr("asd")[0].igetattr("value"))
            assert isinstance(value_node, nodes.Const)
            assert value_node.value == "1"

    def test_enum_nonmember_is_not_a_member(self) -> None:
        """``enum.nonmember`` values must not appear in ``__members__``.

        Regression test for https://github.com/pylint-dev/pylint/issues/6887
        """
        node = builder.extract_node("""
        import enum
        from enum import nonmember

        class Mixed(enum.Enum):  #@
            FLAG = enum.nonmember(True)
            ANNOTATED: bool = nonmember(False)
            RED = 1
        """)
        members = node.locals["__members__"][0]
        assert [key.value for key, _ in members.items] == ["RED"]
        assert isinstance(node.locals["FLAG"][0], nodes.AssignName)
        assert isinstance(node.locals["ANNOTATED"][0], nodes.AssignName)
        assert isinstance(node.locals["RED"][0], bases.Instance)

    def test_enum_with_only_nonmembers_can_be_extended(self) -> None:
        """A base with nothing but ``enum.nonmember`` values has no members."""
        node = builder.extract_node("""
        import enum

        class Base(enum.Enum):  #@
            FLAG = enum.nonmember(True)
        """)
        assert not node.locals["__members__"][0].items

    def test_enum_nonmember_lookalike_is_a_member(self) -> None:
        """Only ``enum.nonmember`` excludes a value from the members."""
        node = builder.extract_node("""
        import enum

        def nonmember(value):
            return value

        class Color(enum.Enum):  #@
            RED = nonmember(1)
        """)
        members = node.locals["__members__"][0]
        assert [key.value for key, _ in members.items] == ["RED"]
