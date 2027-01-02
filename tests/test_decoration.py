# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Tests for the inference of decorated functions."""

from __future__ import annotations

import pytest

from astroid import bases, extract_node, nodes, objects, parse
from astroid.decoration import infer_decorated
from astroid.util import Uninferable

DECORATORS = """
import functools
from unknown import unknown

class Descriptor:
    def __init__(self, func): ...
    def __get__(self, instance, owner=None): ...

class NotDescriptor:
    def __init__(self, func): ...

class Callable:
    def __call__(self, func):
        return func

def identity(func):
    return func

def returns_descriptor(func):
    return Descriptor(func)

def factory(arg):
    def decorator(func):
        return Descriptor(func)
    return decorator

def returns_none(func):
    print(func)

def wrapper_without_metadata(func):
    def inner(*args): ...
    return inner

def wrapper_with_wraps(func):
    @functools.wraps(func)
    def inner(*args): ...
    return inner

def wrapper_with_update_wrapper(func):
    def inner(*args): ...
    functools.update_wrapper(inner, func)
    return inner

if unknown:
    one_of_two = identity
else:
    one_of_two = Callable()

def wrapper_with_other_calls(func):
    @identity
    @functools.wraps(unknown)
    def inner(*args): ...
    print(inner, func)
    unknown(inner, func)
    undefined(inner, func)
    return inner

def global_function(): ...

def replaces(func):
    return global_function

class Method:
    def nested(self): ...

def returns_method(func):
    return Method.nested

def many(func):
    if func == 1:
        return 1
    if func == 2:
        return 2
    if func == 3:
        return 3
    if func == 4:
        return 4
    if func == 5:
        return 5
    return 6

def custom_classmethod(func):
    def inner(cls): ...
    return classmethod(inner)

def recursive(func):
    return decorated
"""


def infer_function(decorators: str) -> list:
    module = parse(f"{DECORATORS}\n{decorators}\ndef decorated(): ...\n")
    return module["decorated"].inferred()


@pytest.mark.parametrize(
    "decorator",
    [
        "identity",
        "Callable()",
        "wrapper_with_wraps",
        "wrapper_with_update_wrapper",
        "functools.lru_cache",
        "functools.lru_cache(maxsize=1)",
        "functools.cache",
        "functools.singledispatch",
        "recursive",
        "one_of_two",
        "wrapper_with_wraps\n@identity",
    ],
)
def test_same_function(decorator: str) -> None:
    (inferred,) = infer_function(f"@{decorator}")
    assert isinstance(inferred, nodes.FunctionDef)
    assert inferred.name == "decorated"


@pytest.mark.parametrize(
    "decorator",
    [
        "unknown",
        "unknown()",
        "undefined",
        "undefined()",
        "slice(0)",
        "many",
        "identity\n@unknown",
        "wrapper_with_wraps\n@unknown",
        "classmethod\n@returns_descriptor",
    ],
)
def test_uninferable(decorator: str) -> None:
    assert infer_function(f"@{decorator}") == [Uninferable]


@pytest.mark.parametrize(
    "decorator,name",
    [
        ("Descriptor", "Descriptor"),
        ("returns_descriptor", "Descriptor"),
        ("factory(1)", "Descriptor"),
        ("NotDescriptor", "NotDescriptor"),
        ("identity\n@NotDescriptor", "NotDescriptor"),
    ],
)
def test_instance(decorator: str, name: str) -> None:
    (inferred,) = infer_function(f"@{decorator}")
    assert isinstance(inferred, bases.Instance)
    assert inferred.name == name


@pytest.mark.parametrize(
    "decorator,name",
    [
        ("wrapper_without_metadata", "inner"),
        ("wrapper_with_other_calls", "inner"),
        ("replaces", "global_function"),
        ("returns_method", "nested"),
    ],
)
def test_other_function(decorator: str, name: str) -> None:
    (inferred,) = infer_function(f"@{decorator}")
    assert inferred.name == name


def test_none() -> None:
    (inferred,) = infer_function("@returns_none")
    assert isinstance(inferred, nodes.Const)
    assert inferred.value is None


def test_result_is_kept() -> None:
    """The decorators are applied once, whatever the context is."""
    module = parse(f"{DECORATORS}\n@Descriptor\ndef decorated(): ...\n")
    assert infer_decorated(module["decorated"]) is infer_decorated(module["decorated"])


@pytest.mark.parametrize(
    "decorator,expected",
    [
        ("Descriptor", type(Uninferable)),
        ("returns_descriptor", type(Uninferable)),
        ("unknown", type(Uninferable)),
        ("NotDescriptor", bases.Instance),
        ("identity", bases.BoundMethod),
        ("wrapper_with_wraps", bases.BoundMethod),
        ("classmethod", bases.BoundMethod),
        ("custom_classmethod", bases.BoundMethod),
        ("staticmethod", nodes.FunctionDef),
        ("functools.singledispatchmethod", bases.BoundMethod),
    ],
)
def test_attribute(decorator: str, expected: type) -> None:
    """A decorator gives the same value as an assignment in the class."""
    node = extract_node(f"""{DECORATORS}
class Apple:
    @{decorator}
    def color(self): ...
Apple().color #@
""")
    (inferred,) = node.inferred()
    assert isinstance(inferred, expected)


def test_call_of_decorated_function() -> None:
    """Regression test for https://github.com/pylint-dev/astroid/issues/574"""
    node = extract_node("""
    def subtract_one(func):
        def inner():
            return func() - 1
        return inner

    @subtract_one
    def five():
        return 5
    five() #@
    """)
    assert node.inferred() == [Uninferable]


def test_accessors_of_inherited_property() -> None:
    node = extract_node("""
    class Fruit:
        @property
        def color(self): ...

    class Apple(Fruit):
        @Fruit.color.getter
        def color(self): ... #@
    """)
    assert node.inferred() == [node]


def test_consecutive_accessors() -> None:
    setter, deleter = extract_node("""
    class Apple:
        @property
        def color(self): ...
        @color.setter
        def color(self, value): ... #@
        @color.deleter
        def color(self): ... #@
    """)
    assert setter.inferred() == [setter]
    assert deleter.inferred() == [deleter]


@pytest.mark.parametrize("decorator", ["unknown", "identity", ""])
def test_setter_of_something_else(decorator: str) -> None:
    node = extract_node(f"""
    from unknown import unknown
    def identity(func):
        return func
    class Apple:
        {"@" if decorator else "# no decorator"}{decorator}
        def color(self): ...
        @color.setter
        def color(self, value): ... #@
    """)
    assert node.inferred() == [Uninferable]


def test_partial_function_is_not_decorated_again() -> None:
    node = extract_node("""
    import functools
    def returns_one(func):
        return 1
    def identity(func):
        return func
    @identity
    def add(left, right): ...
    functools.partial(add, 1) #@
    """)
    (partial,) = node.inferred()
    assert isinstance(partial, objects.PartialFunction)
    assert partial.inferred() == [partial]


@pytest.mark.parametrize("name", ["Optional", "ClassVar", "Literal", "NoReturn"])
def test_special_form(name: str) -> None:
    (inferred,) = extract_node(f"import typing\ntyping.{name}").inferred()
    if not isinstance(inferred, objects.SpecialForm):
        pytest.skip(f"typing.{name} is not a decorated function in this version")
    assert inferred.name == name
    assert inferred.qname() == f"typing.{name}"
    assert inferred.getattr("__getitem__")
