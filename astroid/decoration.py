# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Inference of the value a function is bound to once its decorators are applied."""

from __future__ import annotations

from collections.abc import Iterator

from astroid import bases, nodes, objects
from astroid.context import _DECORATION_CACHE, CallContext, InferenceContext
from astroid.exceptions import InferenceError
from astroid.typing import InferenceResult, SuccessfulInferenceResult
from astroid.util import Uninferable, UninferableBase, safe_infer

MAX_VALUES = 5
"""Give up on a decorator that can return more values than this."""

BUILTIN_BINDERS = frozenset({"builtins.classmethod", "builtins.staticmethod"})
"""``FunctionDef.type`` already describes the effect of these."""

TRANSPARENT_DECORATORS = frozenset(
    {
        # Their attributes are added by ``brain_functools``.
        "functools.cache",
        "functools.lru_cache",
        # Call the function or one it registered, which are all found from it.
        "functools.singledispatch",
        "functools.singledispatchmethod",
        # Returns the wrapper it decorates, only its metadata changes.
        "functools.wraps",
        # Returns a dummy at runtime, but only the signature is of interest.
        "typing.overload",
        "typing_extensions.overload",
        # Only caches the results.
        "typing._tp_cache",
    }
)

SPECIAL_FORMS = frozenset(
    {
        "typing._LiteralSpecialForm",
        "typing._SpecialForm",
        "typing._TypedCacheSpecialForm",
        "typing_extensions._ExtensionsSpecialForm",
        "typing_extensions._LiteralForm",
        "typing_extensions._SpecialForm",
    }
)
"""``typing.ClassVar`` and others are recognized by the name of their function."""

METADATA_COPIERS = frozenset(
    {
        "functools.update_wrapper",
        # The equivalent of ``update_wrapper`` for the import system.
        "_frozen_importlib._wrap",
        "importlib._bootstrap._wrap",
        "importlib._bootstrap_external._check_name._wrap",
    }
)

_IN_PROGRESS: set[nodes.FunctionDef] = set()


class _Value:
    """An argument that is already evaluated."""

    def __init__(self, value: SuccessfulInferenceResult) -> None:
        self.value = value

    def infer(
        self, context: InferenceContext | None = None
    ) -> Iterator[SuccessfulInferenceResult]:
        yield self.value


def infer_decorated(func: nodes.FunctionDef) -> tuple[InferenceResult, ...]:
    """Return the possible values of the name of *func* after its definition.

    A decorator that can't be inferred gives ``Uninferable``. A wrapper that uses
    ``functools.wraps`` gives the function it wraps, whose name and signature it
    takes.
    """
    if func in _DECORATION_CACHE:
        return _DECORATION_CACHE[func]
    # PartialFunction copies the decorators of a function already decorated.
    if type(func) not in {nodes.FunctionDef, nodes.AsyncFunctionDef}:
        return (func,)
    if func in _IN_PROGRESS:
        # Its decorators receive the function itself, and what an argument
        # evaluates to is inferred again by ``AssignName``.
        return (func,)

    outermost = not _IN_PROGRESS
    _IN_PROGRESS.add(func)
    try:
        values: list[InferenceResult] = [func]
        assert func.decorators
        for decorator in reversed(func.decorators.nodes):
            if not (_is_property_accessor(decorator) or _is_transparent(decorator)):
                values = _apply(decorator, values, func)
        result = tuple(values)
    finally:
        _IN_PROGRESS.discard(func)
    # The guard above can affect the result of the inner functions.
    if outermost:
        _DECORATION_CACHE[func] = result
    return result


def _apply(
    decorator: nodes.NodeNG, values: list[InferenceResult], func: nodes.FunctionDef
) -> list[InferenceResult]:
    """Return the possible results of calling *decorator* with each of *values*."""
    if Uninferable in values:
        return [Uninferable]
    results: list[InferenceResult] = []
    try:
        for callee in decorator.infer(context=InferenceContext()):
            if isinstance(callee, UninferableBase) or not callee.callable():
                return [Uninferable]
            for value in values:
                for result in _call(callee, value, func):  # type: ignore[arg-type]
                    if isinstance(result, UninferableBase):
                        return [Uninferable]
                    if not any(result is known for known in results):
                        results.append(result)
                    if len(results) > MAX_VALUES:
                        return [Uninferable]
    except InferenceError:
        return [Uninferable]
    return results or [Uninferable]


def _call(
    callee: SuccessfulInferenceResult,
    value: SuccessfulInferenceResult,
    func: nodes.FunctionDef,
) -> Iterator[InferenceResult]:
    """Infer the call of *callee*, a decorator, with *value*."""
    if isinstance(callee, nodes.ClassDef) and callee.qname() in BUILTIN_BINDERS:
        # How it is bound is only known for the function itself.
        yield value if value is func else Uninferable
        return
    if isinstance(callee, nodes.ClassDef) and callee.qname() in SPECIAL_FORMS:
        yield objects.SpecialForm(callee, func)
        return
    context = InferenceContext()
    context.callcontext = CallContext(
        args=[_Value(value)],  # type: ignore[list-item]
        callee=callee,
    )
    for result in callee.infer_call_result(None, context):  # type: ignore[union-attr]
        if isinstance(result, bases.Instance) and result.qname() in BUILTIN_BINDERS:
            # ``return classmethod(wrapper)``
            yield func
        elif _copies_metadata(result):
            yield value
        else:
            yield result


def _copies_metadata(wrapper: InferenceResult) -> bool:
    """Return whether *wrapper* takes the metadata of the argument of a decorator."""
    if not isinstance(wrapper, nodes.FunctionDef) or not wrapper.parent:
        return False
    decorator = wrapper.parent.scope()
    if not isinstance(decorator, nodes.FunctionDef):
        return False
    parameters = decorator.argnames()
    if wrapper.decorators:
        for node in wrapper.decorators.nodes:
            match node:
                case nodes.Call(
                    args=[nodes.Name(name=wrapped), *_]
                ) if wrapped in parameters and _calls(node, {"functools.wraps"}):
                    return True
    for call in decorator.nodes_of_class(
        nodes.Call, skip_klass=(nodes.FunctionDef, nodes.ClassDef, nodes.Lambda)
    ):
        match call.args:
            case [nodes.Name(name=name), nodes.Name(name=wrapped), *_] if (
                name == wrapper.name
                and wrapped in parameters
                and _calls(call, METADATA_COPIERS)
            ):
                return True
    return False


def _calls(call: nodes.Call, qnames: set[str] | frozenset[str]) -> bool:
    """Return whether *call* can be a call to one of *qnames*."""
    try:
        return any(
            not isinstance(inferred, UninferableBase)
            and inferred.qname() in qnames  # type: ignore[union-attr]
            for inferred in call.func.infer(context=InferenceContext())
        )
    except InferenceError:
        return False


def _is_property_accessor(decorator: nodes.NodeNG) -> bool:
    """Return whether *decorator* is an accessor of a property, like ``x.setter``.

    These are resolved by ``ClassDef.igetattr``, so an accessor is inferred as the
    function it decorates, and can be followed by another one.
    """
    match decorator:
        case nodes.Attribute(attrname="deleter" | "getter" | "setter", expr=expr):
            pass
        case _:
            return False
    inferred = safe_infer(expr)
    if isinstance(inferred, objects.Property):
        return True
    return (
        isinstance(inferred, nodes.FunctionDef)
        and inferred.decorators is not None
        and any(_is_property_accessor(node) for node in inferred.decorators.nodes)
    )


def _is_transparent(decorator: nodes.NodeNG) -> bool:
    """Return whether *decorator* is handled from the function it decorates."""
    if isinstance(decorator, nodes.Call):
        decorator = decorator.func
    try:
        return any(
            isinstance(inferred, (nodes.FunctionDef, nodes.ClassDef))
            and inferred.qname() in TRANSPARENT_DECORATORS
            for inferred in decorator.infer(context=InferenceContext())
        )
    except InferenceError:
        return False
