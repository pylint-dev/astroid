# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

import pytest

import astroid
from astroid import bases, nodes
from astroid.const import PY312_PLUS
from astroid.exceptions import InferenceError
from astroid.util import Uninferable

parametrize_module = pytest.mark.parametrize(
    ("module",), (["dataclasses"], ["pydantic.dataclasses"], ["marshmallow_dataclass"])
)


@parametrize_module
def test_inference_attribute_no_default(module: str):
    """Test inference of dataclass attribute with no default.

    Note that the argument to the constructor is ignored by the inference.
    """
    klass, instance = astroid.extract_node(f"""
    from {module} import dataclass

    @dataclass
    class A:
        name: str

    A.name  #@
    A('hi').name  #@
    """)
    with pytest.raises(InferenceError):
        klass.inferred()

    inferred = instance.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0].name == "str"


@parametrize_module
def test_inference_non_field_default(module: str):
    """Test inference of dataclass attribute with a non-field default."""
    klass, instance = astroid.extract_node(f"""
    from {module} import dataclass

    @dataclass
    class A:
        name: str = 'hi'

    A.name  #@
    A().name  #@
    """)
    inferred = klass.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == "hi"

    inferred = instance.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == "hi"

    assert isinstance(inferred[1], bases.Instance)
    assert inferred[1].name == "str"


@parametrize_module
def test_inference_field_default(module: str):
    """Test inference of dataclass attribute with a field call default
    (default keyword argument given).
    """
    klass, instance = astroid.extract_node(f"""
    from {module} import dataclass
    from dataclasses import field

    @dataclass
    class A:
        name: str = field(default='hi')

    A.name  #@
    A().name  #@
    """)
    inferred = klass.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == "hi"

    inferred = instance.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == "hi"

    assert isinstance(inferred[1], bases.Instance)
    assert inferred[1].name == "str"


@parametrize_module
def test_inference_field_default_factory(module: str):
    """Test inference of dataclass attribute with a field call default
    (default_factory keyword argument given).
    """
    klass, instance = astroid.extract_node(f"""
    from {module} import dataclass
    from dataclasses import field

    @dataclass
    class A:
        name: list = field(default_factory=list)

    A.name  #@
    A().name  #@
    """)
    inferred = klass.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.List)
    assert inferred[0].elts == []

    inferred = instance.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.List)
    assert inferred[0].elts == []

    assert isinstance(inferred[1], bases.Instance)
    assert inferred[1].name == "list"


@parametrize_module
def test_inference_method(module: str):
    """Test inference of dataclass attribute within a method,
    with a default_factory field.

    Based on https://github.com/pylint-dev/pylint/issues/2600
    """
    node = astroid.extract_node(f"""
    from typing import Dict
    from {module} import dataclass
    from dataclasses import field

    @dataclass
    class TestClass:
        foo: str
        bar: str
        baz_dict: Dict[str, str] = field(default_factory=dict)

        def some_func(self) -> None:
            f = self.baz_dict.items  #@
            for key, value in f():
                print(key)
                print(value)
    """)
    inferred = next(node.value.infer())
    assert isinstance(inferred, bases.BoundMethod)


@parametrize_module
def test_inference_no_annotation(module: str):
    """Test that class variables without type annotations are not
    turned into instance attributes.
    """
    class_def, klass, instance = astroid.extract_node(f"""
    from {module} import dataclass

    @dataclass
    class A:
        name = 'hi'

    A  #@
    A.name  #@
    A().name #@
    """)
    inferred = next(class_def.infer())
    assert isinstance(inferred, nodes.ClassDef)
    assert inferred.instance_attrs == {}
    assert inferred.is_dataclass

    # Both the class and instance can still access the attribute
    for node in (klass, instance):
        assert isinstance(node, nodes.NodeNG)
        inferred = node.inferred()
        assert len(inferred) == 1
        assert isinstance(inferred[0], nodes.Const)
        assert inferred[0].value == "hi"


@parametrize_module
def test_inference_class_var(module: str):
    """Test that class variables with a ClassVar type annotations are not
    turned into instance attributes.
    """
    class_def, klass, instance = astroid.extract_node(f"""
    from {module} import dataclass
    from typing import ClassVar

    @dataclass
    class A:
        name: ClassVar[str] = 'hi'

    A #@
    A.name  #@
    A().name #@
    """)
    inferred = next(class_def.infer())
    assert isinstance(inferred, nodes.ClassDef)
    assert inferred.instance_attrs == {}
    assert inferred.is_dataclass

    # Both the class and instance can still access the attribute
    for node in (klass, instance):
        assert isinstance(node, nodes.NodeNG)
        inferred = node.inferred()
        assert len(inferred) == 1
        assert isinstance(inferred[0], nodes.Const)
        assert inferred[0].value == "hi"


@parametrize_module
def test_inference_init_var(module: str):
    """Test that class variables with InitVar type annotations are not
    turned into instance attributes.
    """
    class_def, klass, instance = astroid.extract_node(f"""
    from {module} import dataclass
    from dataclasses import InitVar

    @dataclass
    class A:
        name: InitVar[str] = 'hi'

    A  #@
    A.name  #@
    A().name #@
    """)
    inferred = next(class_def.infer())
    assert isinstance(inferred, nodes.ClassDef)
    assert inferred.instance_attrs == {}
    assert inferred.is_dataclass

    # Both the class and instance can still access the attribute
    for node in (klass, instance):
        assert isinstance(node, nodes.NodeNG)
        inferred = node.inferred()
        assert len(inferred) == 1
        assert isinstance(inferred[0], nodes.Const)
        assert inferred[0].value == "hi"


@parametrize_module
def test_inference_generic_collection_attribute(module: str):
    """Test that an attribute with a generic collection type from the
    typing module is inferred correctly.
    """
    attr_nodes = astroid.extract_node(f"""
    from {module} import dataclass
    from dataclasses import field
    import typing

    @dataclass
    class A:
        dict_prop: typing.Dict[str, str]
        frozenset_prop: typing.FrozenSet[str]
        list_prop: typing.List[str]
        set_prop: typing.Set[str]
        tuple_prop: typing.Tuple[int, str]

    a = A({{}}, frozenset(), [], set(), (1, 'hi'))
    a.dict_prop       #@
    a.frozenset_prop  #@
    a.list_prop       #@
    a.set_prop        #@
    a.tuple_prop      #@
    """)
    names = (
        "Dict",
        "FrozenSet",
        "List",
        "Set",
        "Tuple",
    )
    for node, name in zip(attr_nodes, names):
        inferred = next(node.infer())
        assert isinstance(inferred, bases.Instance)
        assert inferred.name == name


@pytest.mark.parametrize(
    ("module", "typing_module"),
    [
        ("dataclasses", "typing"),
        ("pydantic.dataclasses", "typing"),
        ("pydantic.dataclasses", "collections.abc"),
        ("marshmallow_dataclass", "typing"),
        ("marshmallow_dataclass", "collections.abc"),
    ],
)
def test_inference_callable_attribute(module: str, typing_module: str):
    """Test that an attribute with a Callable annotation is inferred as Uninferable.

    See issue #1129 and pylint-dev/pylint#4895
    """
    instance = astroid.extract_node(f"""
    from {module} import dataclass
    from {typing_module} import Any, Callable

    @dataclass
    class A:
        enabled: Callable[[Any], bool]

    A(lambda x: x == 42).enabled  #@
    """)
    inferred = next(instance.infer())
    assert inferred is Uninferable


@parametrize_module
def test_inference_inherited(module: str):
    """Test that an attribute is inherited from a superclass dataclass."""
    klass1, instance1, klass2, instance2 = astroid.extract_node(f"""
    from {module} import dataclass

    @dataclass
    class A:
        value: int
        name: str = "hi"

    @dataclass
    class B(A):
        new_attr: bool = True

    B.value  #@
    B(1).value  #@
    B.name  #@
    B(1).name  #@
    """)
    with pytest.raises(InferenceError):  # B.value is not defined
        klass1.inferred()

    inferred = instance1.inferred()
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0].name == "int"

    inferred = klass2.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == "hi"

    inferred = instance2.inferred()
    assert len(inferred) == 2
    assert isinstance(inferred[0], nodes.Const)
    assert inferred[0].value == "hi"
    assert isinstance(inferred[1], bases.Instance)
    assert inferred[1].name == "str"


def test_dataclass_order_of_inherited_attributes():
    """Test that an attribute in a child does not get put at the end of the init."""
    child, normal, keyword_only = astroid.extract_node("""
    from dataclass import dataclass


    @dataclass
    class Parent:
        a: str
        b: str


    @dataclass
    class Child(Parent):
        c: str
        a: str


    @dataclass(kw_only=True)
    class KeywordOnlyParent:
        a: int
        b: str


    @dataclass
    class NormalChild(KeywordOnlyParent):
        c: str
        a: str


    @dataclass(kw_only=True)
    class KeywordOnlyChild(KeywordOnlyParent):
        c: str
        a: str


    Child.__init__  #@
    NormalChild.__init__  #@
    KeywordOnlyChild.__init__  #@
    """)
    child_init: bases.UnboundMethod = next(child.infer())
    assert [a.name for a in child_init.args.args] == ["self", "a", "b", "c"]

    normal_init: bases.UnboundMethod = next(normal.infer())
    assert [a.name for a in normal_init.args.args] == ["self", "a", "c"]
    assert [a.name for a in normal_init.args.kwonlyargs] == ["b"]

    keyword_only_init: bases.UnboundMethod = next(keyword_only.infer())
    assert [a.name for a in keyword_only_init.args.args] == ["self"]
    assert [a.name for a in keyword_only_init.args.kwonlyargs] == ["a", "b", "c"]


def test_pydantic_field() -> None:
    """Test that pydantic.Field attributes are currently Uninferable.

    (Eventually, we can extend the brain to support pydantic.Field)
    """
    klass, instance = astroid.extract_node("""
    from pydantic import Field
    from pydantic.dataclasses import dataclass

    @dataclass
    class A:
        name: str = Field("hi")

    A.name  #@
    A().name #@
    """)

    inferred = klass.inferred()
    assert len(inferred) == 1
    assert inferred[0] is Uninferable

    inferred = instance.inferred()
    assert len(inferred) == 2
    assert inferred[0] is Uninferable
    assert isinstance(inferred[1], bases.Instance)
    assert inferred[1].name == "str"


@parametrize_module
def test_init_empty(module: str):
    """Test init for a dataclass with no attributes."""
    node = astroid.extract_node(f"""
    from {module} import dataclass

    @dataclass
    class A:
        pass

    A.__init__  #@
    """)
    init = next(node.infer())
    assert [a.name for a in init.args.args] == ["self"]


@parametrize_module
def test_init_no_defaults(module: str):
    """Test init for a dataclass with attributes and no defaults."""
    node = astroid.extract_node(f"""
    from {module} import dataclass
    from typing import List

    @dataclass
    class A:
        x: int
        y: str
        z: List[bool]

    A.__init__  #@
    """)
    init = next(node.infer())
    assert [a.name for a in init.args.args] == ["self", "x", "y", "z"]
    assert [a.as_string() if a else None for a in init.args.annotations] == [
        None,
        "int",
        "str",
        "List[bool]",
    ]


@parametrize_module
def test_init_defaults(module: str):
    """Test init for a dataclass with attributes and some defaults."""
    node = astroid.extract_node(f"""
    from {module} import dataclass
    from dataclasses import field
    from typing import List

    @dataclass
    class A:
        w: int
        x: int = 10
        y: str = field(default="hi")
        z: List[bool] = field(default_factory=list)

    A.__init__  #@
    """)
    init = next(node.infer())
    assert [a.name for a in init.args.args] == ["self", "w", "x", "y", "z"]
    assert [a.as_string() if a else None for a in init.args.annotations] == [
        None,
        "int",
        "int",
        "str",
        "List[bool]",
    ]
    assert [a.as_string() if a else None for a in init.args.defaults] == [
        "10",
        "'hi'",
        "_HAS_DEFAULT_FACTORY",
    ]


@parametrize_module
def test_default_factory_sentinel_only_added_when_needed(module: str):
    """The _HAS_DEFAULT_FACTORY sentinel should not leak into module locals.

    It is only needed as a default for fields using ``default_factory``.
    """
    without_factory = astroid.parse(f"""
    from {module} import dataclass

    @dataclass
    class A:
        x: int = 10
    """)
    assert "_HAS_DEFAULT_FACTORY" not in without_factory.locals

    with_factory = astroid.parse(f"""
    from {module} import dataclass
    from dataclasses import field
    from typing import List

    @dataclass
    class A:
        x: List[int] = field(default_factory=list)
    """)
    assert "_HAS_DEFAULT_FACTORY" in with_factory.locals


@parametrize_module
def test_init_initvar(module: str):
    """Test init for a dataclass with attributes and an InitVar."""
    node = astroid.extract_node(f"""
    from {module} import dataclass
    from dataclasses import InitVar
    from typing import List

    @dataclass
    class A:
        x: int
        y: str
        init_var: InitVar[int]
        z: List[bool]

    A.__init__  #@
    """)
    init = next(node.infer())
    assert [a.name for a in init.args.args] == ["self", "x", "y", "init_var", "z"]
    assert [a.as_string() if a else None for a in init.args.annotations] == [
        None,
        "int",
        "str",
        "int",
        "List[bool]",
    ]


@parametrize_module
def test_init_decorator_init_false(module: str):
    """Test that no init is generated when init=False is passed to
    dataclass decorator.
    """
    node = astroid.extract_node(f"""
    from {module} import dataclass
    from typing import List

    @dataclass(init=False)
    class A:
        x: int
        y: str
        z: List[bool]

    A.__init__ #@
    """)
    init = next(node.infer())
    assert init._proxied.parent.name == "object"


@parametrize_module
def test_init_field_init_false(module: str):
    """Test init for a dataclass with attributes with a field value where init=False
    (these attributes should not be included in the initializer).
    """
    node = astroid.extract_node(f"""
    from {module} import dataclass
    from dataclasses import field
    from typing import List

    @dataclass
    class A:
        x: int
        y: str
        z: List[bool] = field(init=False)

    A.__init__  #@
    """)
    init = next(node.infer())
    assert [a.name for a in init.args.args] == ["self", "x", "y"]
    assert [a.as_string() if a else None for a in init.args.annotations] == [
        None,
        "int",
        "str",
    ]


@parametrize_module
def test_init_override(module: str):
    """Test init for a dataclass overrides a superclass initializer.

    Based on https://github.com/pylint-dev/pylint/issues/3201
    """
    node = astroid.extract_node(f"""
    from {module} import dataclass
    from typing import List

    class A:
        arg0: str = None

        def __init__(self, arg0):
            raise NotImplementedError

    @dataclass
    class B(A):
        arg1: int = None
        arg2: str = None

    B.__init__  #@
    """)
    init = next(node.infer())
    assert [a.name for a in init.args.args] == ["self", "arg1", "arg2"]
    assert [a.as_string() if a else None for a in init.args.annotations] == [
        None,
        "int",
        "str",
    ]


@parametrize_module
def test_init_attributes_from_superclasses(module: str):
    """Test init for a dataclass that inherits and overrides attributes from
    superclasses.

    Based on https://github.com/pylint-dev/pylint/issues/3201
    """
    node = astroid.extract_node(f"""
    from {module} import dataclass
    from typing import List

    @dataclass
    class A:
        arg0: float
        arg2: str

    @dataclass
    class B(A):
        arg1: int
        arg2: list  # Overrides arg2 from A

    B.__init__  #@
    """)
    init = next(node.infer())
    assert [a.name for a in init.args.args] == ["self", "arg0", "arg2", "arg1"]
    assert [a.as_string() if a else None for a in init.args.annotations] == [
        None,
        "float",
        "list",  # not str
        "int",
    ]


@parametrize_module
def test_invalid_init(module: str):
    """Test that astroid doesn't generate an initializer when attribute order is
    invalid.
    """
    node = astroid.extract_node(f"""
    from {module} import dataclass

    @dataclass
    class A:
        arg1: float = 0.0
        arg2: str

    A.__init__  #@
    """)
    init = next(node.infer())
    assert init._proxied.parent.name == "object"


@parametrize_module
def test_annotated_enclosed_field_call(module: str):
    """Test inference of dataclass attribute with a field call in another function
    call.
    """
    node = astroid.extract_node(f"""
    from {module} import dataclass, field
    from typing import cast

    @dataclass
    class A:
        attribute: int = cast(int, field(default_factory=dict))
    """)
    inferred = node.inferred()
    assert len(inferred) == 1 and isinstance(inferred[0], nodes.ClassDef)
    assert "attribute" in inferred[0].instance_attrs
    assert inferred[0].is_dataclass


@parametrize_module
def test_invalid_field_call(module: str) -> None:
    """Test inference of invalid field call doesn't crash."""
    code = astroid.extract_node(f"""
    from {module} import dataclass, field

    @dataclass
    class A:
        val: field()
    """)
    inferred = code.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.ClassDef)
    assert inferred[0].is_dataclass


def test_non_dataclass_is_not_dataclass() -> None:
    """Test that something that isn't a dataclass has the correct attribute."""
    module = astroid.parse("""
    class A:
        val: field()

    def dataclass():
        return

    @dataclass
    class B:
        val: field()
    """)
    class_a = module.body[0].inferred()
    assert len(class_a) == 1
    assert isinstance(class_a[0], nodes.ClassDef)
    assert not class_a[0].is_dataclass

    class_b = module.body[2].inferred()
    assert len(class_b) == 1
    assert isinstance(class_b[0], nodes.ClassDef)
    assert not class_b[0].is_dataclass


def test_kw_only_sentinel() -> None:
    """Test that the KW_ONLY sentinel doesn't get added to the fields."""
    node_one, node_two, node_three = astroid.extract_node("""
    import dataclasses
    from dataclasses import dataclass, KW_ONLY
    from dataclasses import KW_ONLY as keyword_only

    @dataclass
    class A:
        _: KW_ONLY
        y: str

    A.__init__  #@

    @dataclass
    class B:
        _: keyword_only
        y: str

    B.__init__  #@

    @dataclass
    class C:
        _: dataclasses.KW_ONLY
        y: str

    C.__init__  #@
    """)
    expected = ["self", "y"]
    for node in (node_one, node_two, node_three):
        init = next(node.infer())
        assert [a.name for a in init.args.args] == expected


def test_kw_only_sentinel_other_dataclasses_attr() -> None:
    """Annotating with another ``dataclasses`` attribute (e.g. ``MISSING``)
    that also infers to ``builtins.sentinel`` on Python 3.15+ must not be
    treated as ``KW_ONLY``."""
    node = astroid.extract_node("""
    import dataclasses
    from dataclasses import dataclass

    @dataclass
    class C:
        _: dataclasses.MISSING
        y: str

    C.__init__  #@
    """)
    init = next(node.infer())
    assert [a.name for a in init.args.args] == ["self", "_", "y"]


def test_kw_only_decorator() -> None:
    """Test that we update the signature correctly based on the keyword."""
    foodef, bardef, cee, dee = astroid.extract_node("""
    from dataclasses import dataclass

    @dataclass(kw_only=True)
    class Foo:
        a: int
        e: str


    @dataclass(kw_only=False)
    class Bar(Foo):
        c: int


    @dataclass(kw_only=False)
    class Cee(Bar):
        d: int


    @dataclass(kw_only=True)
    class Dee(Cee):
        ee: int


    Foo.__init__  #@
    Bar.__init__  #@
    Cee.__init__  #@
    Dee.__init__  #@
    """)

    foo_init: bases.UnboundMethod = next(foodef.infer())
    assert [a.name for a in foo_init.args.args] == ["self"]
    assert [a.name for a in foo_init.args.kwonlyargs] == ["a", "e"]

    bar_init: bases.UnboundMethod = next(bardef.infer())
    assert [a.name for a in bar_init.args.args] == ["self", "c"]
    assert [a.name for a in bar_init.args.kwonlyargs] == ["a", "e"]

    cee_init: bases.UnboundMethod = next(cee.infer())
    assert [a.name for a in cee_init.args.args] == ["self", "c", "d"]
    assert [a.name for a in cee_init.args.kwonlyargs] == ["a", "e"]

    dee_init: bases.UnboundMethod = next(dee.infer())
    assert [a.name for a in dee_init.args.args] == ["self", "c", "d"]
    assert [a.name for a in dee_init.args.kwonlyargs] == ["a", "e", "ee"]


def test_kw_only_in_field_call() -> None:
    """Test that keyword only fields get correctly put at the end of the __init__."""

    first, second, third = astroid.extract_node("""
    from dataclasses import dataclass, field

    @dataclass
    class Parent:
        p1: int = field(kw_only=True, default=0)

    @dataclass
    class Child(Parent):
        c1: str

    @dataclass(kw_only=True)
    class GrandChild(Child):
        p2: int = field(kw_only=False, default=1)
        p3: int = field(kw_only=True, default=2)

    Parent.__init__  #@
    Child.__init__ #@
    GrandChild.__init__ #@
    """)

    first_init: bases.UnboundMethod = next(first.infer())
    assert [a.name for a in first_init.args.args] == ["self"]
    assert [a.name for a in first_init.args.kwonlyargs] == ["p1"]
    assert [d.value for d in first_init.args.kw_defaults] == [0]

    second_init: bases.UnboundMethod = next(second.infer())
    assert [a.name for a in second_init.args.args] == ["self", "c1"]
    assert [a.name for a in second_init.args.kwonlyargs] == ["p1"]
    assert [d.value for d in second_init.args.kw_defaults] == [0]

    third_init: bases.UnboundMethod = next(third.infer())
    assert [a.name for a in third_init.args.args] == ["self", "c1", "p2"]
    assert [a.name for a in third_init.args.kwonlyargs] == ["p1", "p3"]
    assert [d.value for d in third_init.args.defaults] == [1]
    assert [d.value for d in third_init.args.kw_defaults] == [0, 2]


def test_dataclass_with_unknown_base() -> None:
    """Regression test for dataclasses with unknown base classes.

    Reported in https://github.com/pylint-dev/pylint/issues/7418
    """
    node = astroid.extract_node("""
    import dataclasses

    from unknown import Unknown


    @dataclasses.dataclass
    class MyDataclass(Unknown):
        pass

    MyDataclass()
    """)

    assert next(node.infer())


def test_dataclass_with_unknown_typing() -> None:
    """Regression test for dataclasses with unknown base classes.

    Reported in https://github.com/pylint-dev/pylint/issues/7422
    """
    node = astroid.extract_node("""
    from dataclasses import dataclass, InitVar


    @dataclass
    class TestClass:
        '''Test Class'''

        config: InitVar = None

    TestClass.__init__  #@
    """)

    init_def: bases.UnboundMethod = next(node.infer())
    assert [a.name for a in init_def.args.args] == ["self", "config"]


def test_dataclass_with_default_factory() -> None:
    """Regression test for dataclasses with default values.

    Reported in https://github.com/pylint-dev/pylint/issues/7425
    """
    bad_node, good_node = astroid.extract_node("""
    from dataclasses import dataclass
    from typing import Union

    @dataclass
    class BadExampleParentClass:
        xyz: Union[str, int]

    @dataclass
    class BadExampleClass(BadExampleParentClass):
        xyz: str = ""

    BadExampleClass.__init__  #@

    @dataclass
    class GoodExampleParentClass:
        xyz: str

    @dataclass
    class GoodExampleClass(GoodExampleParentClass):
        xyz: str = ""

    GoodExampleClass.__init__  #@
    """)

    bad_init: bases.UnboundMethod = next(bad_node.infer())
    assert bad_init.args.defaults
    assert [a.name for a in bad_init.args.args] == ["self", "xyz"]

    good_init: bases.UnboundMethod = next(good_node.infer())
    assert bad_init.args.defaults
    assert [a.name for a in good_init.args.args] == ["self", "xyz"]


def test_dataclass_with_multiple_inheritance() -> None:
    """Regression test for dataclasses with multiple inheritance.

    Reported in https://github.com/pylint-dev/pylint/issues/7427
    Reported in https://github.com/pylint-dev/pylint/issues/7434
    """
    first, second, overwritten, overwriting, mixed = astroid.extract_node("""
    from dataclasses import dataclass

    @dataclass
    class BaseParent:
        _abc: int = 1

    @dataclass
    class AnotherParent:
        ef: int = 2

    @dataclass
    class FirstChild(BaseParent, AnotherParent):
        ghi: int = 3

    @dataclass
    class ConvolutedParent(AnotherParent):
        '''Convoluted Parent'''

    @dataclass
    class SecondChild(BaseParent, ConvolutedParent):
        jkl: int = 4

    @dataclass
    class OverwritingParent:
        ef: str = "2"

    @dataclass
    class OverwrittenChild(OverwritingParent, AnotherParent):
        '''Overwritten Child'''

    @dataclass
    class OverwritingChild(BaseParent, AnotherParent):
        _abc: float = 1.0
        ef: float = 2.0

    class NotADataclassParent:
        ef: int = 2

    @dataclass
    class ChildWithMixedParents(BaseParent, NotADataclassParent):
        ghi: int = 3

    FirstChild.__init__  #@
    SecondChild.__init__  #@
    OverwrittenChild.__init__  #@
    OverwritingChild.__init__  #@
    ChildWithMixedParents.__init__  #@
    """)

    first_init: bases.UnboundMethod = next(first.infer())
    assert [a.name for a in first_init.args.args] == ["self", "ef", "_abc", "ghi"]
    assert [a.value for a in first_init.args.defaults] == [2, 1, 3]

    second_init: bases.UnboundMethod = next(second.infer())
    assert [a.name for a in second_init.args.args] == ["self", "ef", "_abc", "jkl"]
    assert [a.value for a in second_init.args.defaults] == [2, 1, 4]

    overwritten_init: bases.UnboundMethod = next(overwritten.infer())
    assert [a.name for a in overwritten_init.args.args] == ["self", "ef"]
    assert [a.value for a in overwritten_init.args.defaults] == ["2"]

    overwriting_init: bases.UnboundMethod = next(overwriting.infer())
    assert [a.name for a in overwriting_init.args.args] == ["self", "ef", "_abc"]
    assert [a.value for a in overwriting_init.args.defaults] == [2.0, 1.0]

    mixed_init: bases.UnboundMethod = next(mixed.infer())
    assert [a.name for a in mixed_init.args.args] == ["self", "_abc", "ghi"]
    assert [a.value for a in mixed_init.args.defaults] == [1, 3]

    first = astroid.extract_node("""
    from dataclasses import dataclass

    @dataclass
    class BaseParent:
        required: bool

    @dataclass
    class FirstChild(BaseParent):
        ...

    @dataclass
    class SecondChild(BaseParent):
        optional: bool = False

    @dataclass
    class GrandChild(FirstChild, SecondChild):
        ...

    GrandChild.__init__  #@
    """)

    first_init: bases.UnboundMethod = next(first.infer())
    assert [a.name for a in first_init.args.args] == ["self", "required", "optional"]
    assert [a.value for a in first_init.args.defaults] == [False]


@pytest.mark.xfail(reason="Transforms returning Uninferable isn't supported.")
def test_dataclass_non_default_argument_after_default() -> None:
    """Test that a non-default argument after a default argument is not allowed.

    This should succeed, but the dataclass brain is a transform
    which currently can't return an Uninferable correctly. Therefore, we can't
    set the dataclass ClassDef node to be Uninferable currently.
    Eventually it can be merged into test_dataclass_with_multiple_inheritance.
    """

    impossible = astroid.extract_node("""
    from dataclasses import dataclass

    @dataclass
    class BaseParent:
        required: bool

    @dataclass
    class FirstChild(BaseParent):
        ...

    @dataclass
    class SecondChild(BaseParent):
        optional: bool = False

    @dataclass
    class ThirdChild:
        other: bool = False

    @dataclass
    class ImpossibleGrandChild(FirstChild, SecondChild, ThirdChild):
        ...

    ImpossibleGrandChild() #@
    """)

    assert next(impossible.infer()) is Uninferable


def test_dataclass_with_field_init_is_false() -> None:
    """When init=False it shouldn't end up in the __init__."""
    first, second, second_child, third_child, third = astroid.extract_node("""
    from dataclasses import dataclass, field


    @dataclass
    class First:
        a: int

    @dataclass
    class Second(First):
        a: int = field(init=False, default=1)

    @dataclass
    class SecondChild(Second):
        a: float

    @dataclass
    class ThirdChild(SecondChild):
        a: str

    @dataclass
    class Third(First):
        a: str

    First.__init__  #@
    Second.__init__  #@
    SecondChild.__init__  #@
    ThirdChild.__init__  #@
    Third.__init__  #@
    """)

    first_init: bases.UnboundMethod = next(first.infer())
    assert [a.name for a in first_init.args.args] == ["self", "a"]
    assert [a.value for a in first_init.args.defaults] == []

    second_init: bases.UnboundMethod = next(second.infer())
    assert [a.name for a in second_init.args.args] == ["self"]
    assert [a.value for a in second_init.args.defaults] == []

    second_child_init: bases.UnboundMethod = next(second_child.infer())
    assert [a.name for a in second_child_init.args.args] == ["self", "a"]
    assert [a.value for a in second_child_init.args.defaults] == [1]

    third_child_init: bases.UnboundMethod = next(third_child.infer())
    assert [a.name for a in third_child_init.args.args] == ["self", "a"]
    assert [a.value for a in third_child_init.args.defaults] == [1]

    third_init: bases.UnboundMethod = next(third.infer())
    assert [a.name for a in third_init.args.args] == ["self", "a"]
    assert [a.value for a in third_init.args.defaults] == []


def test_dataclass_with_field_init_is_false_without_default() -> None:
    """A parent field() without a default gives no default to the child."""
    node = astroid.extract_node("""
    from dataclasses import dataclass, field

    @dataclass
    class Parent:
        a: int = field(init=False)

    @dataclass
    class Child(Parent):
        a: int

    Child.__init__  #@
    """)

    child_init: bases.UnboundMethod = next(node.infer())
    assert [a.name for a in child_init.args.args] == ["self", "a"]
    assert child_init.args.defaults == []


def test_dataclass_inits_of_non_dataclasses() -> None:
    """Regression test for __init__ mangling for non dataclasses.

    Regression test against changes tested in test_dataclass_with_multiple_inheritance
    """
    first, second, third = astroid.extract_node("""
    from dataclasses import dataclass

    @dataclass
    class DataclassParent:
        _abc: int = 1


    class NotADataclassParent:
        ef: int = 2


    class FirstChild(DataclassParent, NotADataclassParent):
        ghi: int = 3


    class SecondChild(DataclassParent, NotADataclassParent):
        ghi: int = 3

        def __init__(self, ef: int = 3):
            self.ef = ef


    class ThirdChild(NotADataclassParent, DataclassParent):
        ghi: int = 3

        def __init__(self, ef: int = 3):
            self.ef = ef

    FirstChild.__init__  #@
    SecondChild.__init__  #@
    ThirdChild.__init__  #@
    """)

    first_init: bases.UnboundMethod = next(first.infer())
    assert [a.name for a in first_init.args.args] == ["self", "_abc"]
    assert [a.value for a in first_init.args.defaults] == [1]

    second_init: bases.UnboundMethod = next(second.infer())
    assert [a.name for a in second_init.args.args] == ["self", "ef"]
    assert [a.value for a in second_init.args.defaults] == [3]

    third_init: bases.UnboundMethod = next(third.infer())
    assert [a.name for a in third_init.args.args] == ["self", "ef"]
    assert [a.value for a in third_init.args.defaults] == [3]


def test_dataclass_with_properties() -> None:
    """Tests for __init__ creation for dataclasses that use properties."""
    first, second, third = astroid.extract_node("""
    from dataclasses import dataclass

    @dataclass
    class Dataclass:
        attr: int

        @property
        def attr(self) -> int:
            return 1

        @attr.setter
        def attr(self, value: int) -> None:
            pass

    class ParentOne(Dataclass):
        '''Docstring'''

    @dataclass
    class ParentTwo(Dataclass):
        '''Docstring'''

    Dataclass.__init__  #@
    ParentOne.__init__  #@
    ParentTwo.__init__  #@
    """)

    first_init: bases.UnboundMethod = next(first.infer())
    assert [a.name for a in first_init.args.args] == ["self", "attr"]
    assert [a.value for a in first_init.args.defaults] == [1]

    second_init: bases.UnboundMethod = next(second.infer())
    assert [a.name for a in second_init.args.args] == ["self", "attr"]
    assert [a.value for a in second_init.args.defaults] == [1]

    third_init: bases.UnboundMethod = next(third.infer())
    assert [a.name for a in third_init.args.args] == ["self", "attr"]
    assert [a.value for a in third_init.args.defaults] == [1]

    fourth = astroid.extract_node("""
    from dataclasses import dataclass

    @dataclass
    class Dataclass:
        other_attr: str
        attr: str

        @property
        def attr(self) -> str:
            return self.other_attr[-1]

        @attr.setter
        def attr(self, value: int) -> None:
            pass

    Dataclass.__init__  #@
    """)

    fourth_init: bases.UnboundMethod = next(fourth.infer())
    assert [a.name for a in fourth_init.args.args] == ["self", "other_attr", "attr"]
    assert [a.name for a in fourth_init.args.defaults] == ["Uninferable"]


def test_dataclass_with_duplicate_bases_no_crash():
    """Regression test for https://github.com/pylint-dev/astroid/issues/2628.

    A dataclass inheriting from a class with duplicate bases in MRO
    (e.g., Protocol appearing both directly and indirectly) should not
    crash with DuplicateBasesError during AST transformation.
    """
    code = """
    import dataclasses
    from typing import TypeVar, Protocol

    BaseT = TypeVar("BaseT")
    T = TypeVar("T", bound=BaseT)

    class ConfigBase(Protocol[BaseT]):
        ...

    class Config(ConfigBase[T], Protocol[T]):
        ...

    @dataclasses.dataclass
    class DatasetConfig(Config[T]):
        name: str = "default"

    DatasetConfig.__init__  #@
    """
    node = astroid.extract_node(code)
    # Should not raise DuplicateBasesError — graceful degradation instead
    inferred = next(node.infer())
    assert inferred is not None


def test_dataclass_with_duplicate_bases_field_default():
    """Regression test for _get_previous_field_default with broken MRO.

    When a parent dataclass defines a field with a default and a child (with
    duplicate bases in its MRO) re-annotates that field without a value,
    _get_previous_field_default should not crash with DuplicateBasesError.

    See https://github.com/pylint-dev/astroid/issues/2628.
    """
    code = """
    import dataclasses
    from typing import TypeVar, Protocol

    BaseT = TypeVar("BaseT")
    T = TypeVar("T", bound=BaseT)

    class ConfigBase(Protocol[BaseT]):
        ...

    class Config(ConfigBase[T], Protocol[T]):
        ...

    @dataclasses.dataclass
    class BaseConfig(Config[T]):
        name: str = "default"

    @dataclasses.dataclass
    class ChildConfig(BaseConfig[T]):
        name: str

    ChildConfig.__init__  #@
    """
    node = astroid.extract_node(code)
    # Should not raise DuplicateBasesError in _get_previous_field_default
    inferred = next(node.infer())
    assert inferred is not None


def test_dataclass_base_with_annotated_init_no_crash():
    """Regression test for https://github.com/pylint-dev/astroid/issues/3200.

    A base dataclass can bind ``__init__`` to something that is not a function
    by annotating it as a field. Collecting the arguments of such a base should
    not crash with an AttributeError.
    """
    node = astroid.extract_node("""
    from dataclasses import dataclass

    @dataclass
    class A:
        __init__: int

    @dataclass
    class B(A):
        pass

    B.__init__  #@
    """)

    inferred = next(node.infer())
    assert isinstance(inferred, bases.UnboundMethod)
    assert [a.name for a in inferred.args.args] == ["self"]


def test_replace_returns_instance_of_caller_type() -> None:
    """dataclasses.replace(obj, ...) should infer to an instance of obj's class."""
    node = astroid.extract_node("""
    import dataclasses
    from dataclasses import dataclass

    @dataclass
    class Point:
        x: float
        y: float

    p = Point(1.0, 2.0)
    dataclasses.replace(p, x=3.0)  #@
    """)
    inferred = list(node.infer())
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0].name == "Point"


def test_replace_returns_subclass_instance() -> None:
    """dataclasses.replace propagates the concrete subclass type, not the base."""
    node = astroid.extract_node("""
    import dataclasses
    from dataclasses import dataclass
    from typing import ClassVar, Generic, TypeVar
    try:
        from typing import Self
    except ImportError:
        from typing_extensions import Self
    from abc import ABC

    _T = TypeVar("_T", covariant=True)

    class Base(Generic[_T], ABC):
        __dataclass_fields__: ClassVar
        def rebuild(self, items) -> Self:
            return dataclasses.replace(self, **{"items": items})

    @dataclass
    class Child(Base[_T]):
        items: tuple = ()

    c = Child()
    c.rebuild(())  #@
    """)
    inferred = list(node.infer())
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0].name == "Child"


@pytest.mark.skipif(
    not PY312_PLUS, reason="PEP 695 generic syntax requires Python 3.12+"
)
def test_replace_pep695_generic_base() -> None:
    """dataclasses.replace propagates the concrete subclass for PEP 695 generics."""
    node = astroid.extract_node("""
    import dataclasses
    from dataclasses import dataclass
    from typing import ClassVar, Self
    from abc import ABC

    class Base[T](ABC):
        __dataclass_fields__: ClassVar
        def rebuild(self, items) -> Self:
            return dataclasses.replace(self, **{"items": items})

    @dataclass
    class Child(Base):
        items: tuple = ()

    c = Child()
    c.rebuild(())  #@
    """)
    inferred = list(node.infer())
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0].name == "Child"


def test_replace_uninferable_first_arg() -> None:
    """When the first arg can't be inferred, replace yields Uninferable."""
    node = astroid.extract_node("""
    import dataclasses
    dataclasses.replace(undefined_name)  #@
    """)
    inferred = list(node.infer())
    assert len(inferred) == 1
    assert inferred[0] is Uninferable


def test_replace_ambiguous_first_arg() -> None:
    """When the first arg has several possible types, replace yields Uninferable."""
    node = astroid.extract_node("""
    import dataclasses
    from dataclasses import dataclass

    @dataclass
    class A:
        x: int = 0

    @dataclass
    class B:
        x: int = 0

    def f(cond):
        obj = A() if cond else B()
        dataclasses.replace(obj, x=1)  #@
    """)
    inferred = list(node.infer())
    assert inferred == [Uninferable]


def test_replace_classdef_first_arg() -> None:
    """Passing the class itself raises TypeError at runtime, so it is Uninferable."""
    node = astroid.extract_node("""
    import dataclasses
    from dataclasses import dataclass

    @dataclass
    class Point:
        x: float = 0.0

    dataclasses.replace(Point)  #@
    """)
    inferred = list(node.infer())
    assert inferred == [Uninferable]


def test_replace_non_instance_non_class_falls_back() -> None:
    """A first arg that is neither Instance nor ClassDef falls back to default inference.

    ``replace(<module>)`` raises TypeError at runtime, and the stdlib body the
    fallback walks cannot infer a return value either, so this is Uninferable.
    """
    node = astroid.extract_node("""
    import os
    import dataclasses
    dataclasses.replace(os)  #@
    """)
    inferred = list(node.infer())
    assert inferred == [Uninferable]


def test_replace_no_args() -> None:
    """dataclasses.replace with no args is a TypeError at runtime, so Uninferable."""
    node = astroid.extract_node("""
    import dataclasses
    dataclasses.replace()  #@
    """)
    inferred = list(node.infer())
    assert inferred == [Uninferable]


def test_replace_bare_name_form() -> None:
    """``from dataclasses import replace; replace(obj, ...)`` is handled."""
    node = astroid.extract_node("""
    from dataclasses import dataclass, replace

    @dataclass
    class Point:
        x: float
        y: float

    p = Point(1.0, 2.0)
    replace(p, x=3.0)  #@
    """)
    inferred = list(node.infer())
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0].name == "Point"


def test_replace_frozen_dataclass() -> None:
    """dataclasses.replace on a frozen dataclass returns an instance of the same type."""
    node = astroid.extract_node("""
    import dataclasses
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class FrozenPoint:
        x: float
        y: float

    p = FrozenPoint(1.0, 2.0)
    dataclasses.replace(p, x=3.0)  #@
    """)
    inferred = list(node.infer())
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0].name == "FrozenPoint"


def test_property_default_huge_int_does_not_crash() -> None:
    """A field shadowed by a property returning an integer too large to ``repr()``
    (past ``sys.get_int_max_str_digits()``) must not crash the dataclass
    transform, and the generated ``__init__`` keeps that integer as the default.
    """
    klass, call = astroid.extract_node("""
    from dataclasses import dataclass

    @dataclass
    class A:  #@
        x: int
        @property
        def x(self):
            return 10 ** 5000

    A(1)  #@
    """)
    init = klass.locals["__init__"][0]
    assert [a.name for a in init.args.args] == ["self", "x"]
    default = init.args.defaults[0]
    assert isinstance(default, nodes.Const)
    assert default.value == 10**5000

    inferred = list(call.infer())
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0].name == "A"


DATACLASS_TRANSFORMS = """
import dataclasses
from dataclasses import dataclass, field
from {module} import dataclass_transform

@dataclass_transform(field_specifiers=(field,))
def decorator(cls):
    return dataclass(cls)

@dataclass_transform(field_specifiers=(field,))
def decorator_with_arguments(*, frozen=False):
    return dataclass(frozen=frozen)

class Registry:
    @dataclass_transform(field_specifiers=(field,))
    def method(self, cls):
        return dataclass(cls)

registry = Registry()

@dataclass_transform(field_specifiers=(field,))
class Meta(type):
    def __new__(mcs, name, bases, namespace):
        return dataclass(super().__new__(mcs, name, bases, namespace))

class SubMeta(Meta):
    not_a_field: int = 1

class WithMeta(metaclass=Meta):
    pass

class WithSubMeta(metaclass=SubMeta):
    pass

@dataclass_transform(field_specifiers=(field,))
class Base:
    not_a_field: int = 1

    def __init_subclass__(cls):
        dataclass(cls)

class Child(Base):
    pass
"""

parametrize_transform = pytest.mark.parametrize(
    "class_definition",
    [
        "@decorator\nclass A:",
        "@decorator_with_arguments(frozen=True)\nclass A:",
        "@registry.method\nclass A:",
        "class A(metaclass=Meta):",
        "class A(WithMeta):",
        "class A(WithSubMeta):",
        "class A(Base):",
        "class A(Child):",
    ],
)


@pytest.mark.parametrize("module", ["typing", "typing_extensions"])
@parametrize_transform
def test_dataclass_transform_fields(class_definition: str, module: str) -> None:
    """Test that the fields of a class using PEP 681 are inferred.

    Regression test for https://github.com/pylint-dev/pylint/issues/7437
    """
    code = DATACLASS_TRANSFORMS.format(module=module) + f"""
{class_definition}
    name: str
    items: list = field(default_factory=list)
    count: int = field(default=1)

A.__class__ #@
A().name #@
A().items #@
A().count #@
"""
    module_node = astroid.parse(code)
    klass = module_node["A"]
    assert klass.is_dataclass
    assert set(klass.instance_attrs) == {"name", "items", "count"}

    name, items, count = (stmt.value for stmt in module_node.body[-3:])
    assert [i.pytype() for i in name.inferred()] == ["builtins.str"]
    assert [i.pytype() for i in items.inferred()] == ["builtins.list"] * 2
    assert [i.pytype() for i in count.inferred()] == ["builtins.int"] * 2


@parametrize_transform
def test_dataclass_transform_does_not_generate_init(class_definition: str) -> None:
    """Test that no ``__init__`` is added: its signature depends on the library."""
    code = DATACLASS_TRANSFORMS.format(module="typing") + f"""
{class_definition}
    name: str
"""
    assert "__init__" not in astroid.parse(code)["A"].locals


def test_dataclass_transform_marked_class_is_not_a_dataclass() -> None:
    """Test that the attributes of marked classes and metaclasses are not fields."""
    module = astroid.parse(DATACLASS_TRANSFORMS.format(module="typing"))
    for name in ("Base", "Meta", "SubMeta", "Registry"):
        assert not module[name].is_dataclass
        assert not module[name].instance_attrs


def test_dataclass_transform_on_overload() -> None:
    """Test that the marker can be on an overload instead of the implementation."""
    module = astroid.parse("""
    from typing import dataclass_transform, overload

    @overload
    @dataclass_transform()
    def decorator(cls: type) -> type: ...
    @overload
    def decorator(cls: None) -> None: ...
    def decorator(cls):
        return cls

    @decorator
    class A:
        name: str
    """)
    assert module["A"].is_dataclass


def test_dataclass_transform_unknown_module() -> None:
    """Test that the name is used if the module of the marker is not installed."""
    module = astroid.parse("""
    import missing_module
    from missing_module import dataclass_transform

    @dataclass_transform()
    def by_name(cls):
        return cls

    @missing_module.dataclass_transform()
    def by_attribute(cls):
        return cls

    @missing_module.other()
    def other(cls):
        return cls

    @missing_module.factories[0]()
    def subscript(cls):
        return cls

    @by_name
    class A:
        name: str

    @by_attribute
    class B:
        name: str

    @other
    class C:
        name: str

    @subscript
    class D:
        name: str
    """)
    assert module["A"].is_dataclass
    assert module["B"].is_dataclass
    assert not module["C"].is_dataclass
    assert not module["D"].is_dataclass


def test_dataclass_transform_other_function_with_the_same_name() -> None:
    """Test that a user-defined ``dataclass_transform`` is not the marker."""
    module = astroid.parse("""
    def dataclass_transform():
        return lambda cls: cls

    @dataclass_transform()
    def decorator(cls):
        return cls

    @decorator
    class A:
        name: str
    """)
    assert not module["A"].is_dataclass


def test_dataclass_transform_descriptor_field() -> None:
    """Test that a field with a descriptor type is not inferred as the descriptor.

    What it returns is known by its ``__get__`` method only, like ``Mapped`` in
    SQLAlchemy.
    """
    node = astroid.extract_node("""
    from typing import Generic, TypeVar, dataclass_transform

    T = TypeVar("T")

    class Descriptor(Generic[T]):
        def __get__(self, instance, owner): ...

    class Mapped(Descriptor[T]):
        pass

    @dataclass_transform()
    class Base: ...

    class A(Base):
        name: Mapped[str]

    A().name #@
    """)
    assert node.inferred() == [Uninferable]


def test_dataclass_inheriting_from_dataclass_transform() -> None:
    """Test that the ``__init__`` of a transformed base is not used for a dataclass."""
    module = astroid.parse(DATACLASS_TRANSFORMS.format(module="typing") + """
class Model(Base):
    first: int

    def __init__(self, **data):
        pass

@dataclass
class A(Model):
    second: int
""")
    assert module["Model"].is_dataclass
    assert module["A"].is_dataclass
    assert [a.name for a in module["A"].locals["__init__"][0].args.args] == [
        "self",
        "second",
    ]
