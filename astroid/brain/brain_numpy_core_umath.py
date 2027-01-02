# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

# Note: starting with version 1.18 numpy module has `__getattr__` method which prevent
# `pylint` to emit `no-member` message for all numpy's attributes. (see pylint's module
# typecheck in `_emit_no_member` function)

"""Astroid hooks for numpy.core.umath and numpy._core.umath modules."""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import cache

from astroid import bases, nodes, util
from astroid.brain.brain_numpy_utils import (
    attribute_name_looks_like_numpy_member,
    numpy_version_2_or_later,
)
from astroid.brain.helpers import register_module_extender
from astroid.builder import parse
from astroid.context import InferenceContext
from astroid.exceptions import (
    AttributeInferenceError,
    InferenceError,
    UseInferenceDefault,
)
from astroid.inference_tip import inference_tip
from astroid.manager import AstroidManager
from astroid.typing import InferenceResult, SuccessfulInferenceResult


def _numpy_core_umath_source() -> str:
    opt_args = (
        """out=None, where=True, casting='same_kind', order='K', """
        """dtype=None, subok=True"""
    )
    src = f"""
    class FakeUfunc:
        def __init__(self):
            self.__doc__ = str()
            self.__name__ = str()
            self.nin = 0
            self.nout = 0
            self.nargs = 0
            self.ntypes = 0
            self.types = None
            self.identity = None
            self.signature = None

        @classmethod
        def reduce(cls, a, axis=None, dtype=None, out=None):
            return numpy.ndarray([0, 0])

        @classmethod
        def accumulate(cls, array, axis=None, dtype=None, out=None):
            return numpy.ndarray([0, 0])

        @classmethod
        def reduceat(cls, a, indices, axis=None, dtype=None, out=None):
            return numpy.ndarray([0, 0])

        @classmethod
        def outer(cls, A, B, **kwargs):
            return numpy.ndarray([0, 0])

        @classmethod
        def at(cls, a, indices, b=None):
            return numpy.ndarray([0, 0])

    class FakeUfuncOneArg(FakeUfunc):
        def __call__(self, x, {opt_args:s}):
            return numpy.ndarray([0, 0])

    class FakeUfuncOneArgBis(FakeUfunc):
        def __call__(self, x, {opt_args:s}):
            return numpy.ndarray([0, 0]), numpy.ndarray([0, 0])

    class FakeUfuncTwoArgs(FakeUfunc):
        def __call__(self, x1, x2, {opt_args:s}):
            return numpy.ndarray([0, 0])

    # Constants
    e = 2.718281828459045
    euler_gamma = 0.5772156649015329

    # One arg functions with optional kwargs
    arccos = FakeUfuncOneArg()
    arccosh = FakeUfuncOneArg()
    arcsin = FakeUfuncOneArg()
    arcsinh = FakeUfuncOneArg()
    arctan = FakeUfuncOneArg()
    arctanh = FakeUfuncOneArg()
    cbrt = FakeUfuncOneArg()
    conj = FakeUfuncOneArg()
    conjugate = FakeUfuncOneArg()
    cosh = FakeUfuncOneArg()
    deg2rad = FakeUfuncOneArg()
    degrees = FakeUfuncOneArg()
    exp2 = FakeUfuncOneArg()
    expm1 = FakeUfuncOneArg()
    fabs = FakeUfuncOneArg()
    frexp = FakeUfuncOneArgBis()
    isfinite = FakeUfuncOneArg()
    isinf = FakeUfuncOneArg()
    log = FakeUfuncOneArg()
    log1p = FakeUfuncOneArg()
    log2 = FakeUfuncOneArg()
    logical_not = FakeUfuncOneArg()
    modf = FakeUfuncOneArgBis()
    negative = FakeUfuncOneArg()
    positive = FakeUfuncOneArg()
    rad2deg = FakeUfuncOneArg()
    radians = FakeUfuncOneArg()
    reciprocal = FakeUfuncOneArg()
    rint = FakeUfuncOneArg()
    sign = FakeUfuncOneArg()
    signbit = FakeUfuncOneArg()
    sinh = FakeUfuncOneArg()
    spacing = FakeUfuncOneArg()
    square = FakeUfuncOneArg()
    tan = FakeUfuncOneArg()
    tanh = FakeUfuncOneArg()
    trunc = FakeUfuncOneArg()

    # Two args functions with optional kwargs
    add = FakeUfuncTwoArgs()
    bitwise_and = FakeUfuncTwoArgs()
    bitwise_or = FakeUfuncTwoArgs()
    bitwise_xor = FakeUfuncTwoArgs()
    copysign = FakeUfuncTwoArgs()
    divide = FakeUfuncTwoArgs()
    divmod = FakeUfuncTwoArgs()
    equal = FakeUfuncTwoArgs()
    float_power = FakeUfuncTwoArgs()
    floor_divide = FakeUfuncTwoArgs()
    fmax = FakeUfuncTwoArgs()
    fmin = FakeUfuncTwoArgs()
    fmod = FakeUfuncTwoArgs()
    greater = FakeUfuncTwoArgs()
    gcd = FakeUfuncTwoArgs()
    hypot = FakeUfuncTwoArgs()
    heaviside = FakeUfuncTwoArgs()
    lcm = FakeUfuncTwoArgs()
    ldexp = FakeUfuncTwoArgs()
    left_shift = FakeUfuncTwoArgs()
    less = FakeUfuncTwoArgs()
    logaddexp = FakeUfuncTwoArgs()
    logaddexp2 = FakeUfuncTwoArgs()
    logical_and = FakeUfuncTwoArgs()
    logical_or = FakeUfuncTwoArgs()
    logical_xor = FakeUfuncTwoArgs()
    maximum = FakeUfuncTwoArgs()
    minimum = FakeUfuncTwoArgs()
    multiply = FakeUfuncTwoArgs()
    nextafter = FakeUfuncTwoArgs()
    not_equal = FakeUfuncTwoArgs()
    power = FakeUfuncTwoArgs()
    remainder = FakeUfuncTwoArgs()
    right_shift = FakeUfuncTwoArgs()
    subtract = FakeUfuncTwoArgs()
    true_divide = FakeUfuncTwoArgs()
    """
    if numpy_version_2_or_later():
        # New ufuncs added in NumPy 2.0.
        src += """
    bitwise_count = FakeUfuncOneArg()
    """
    return src


def numpy_core_umath_transform() -> nodes.Module:
    return parse(_numpy_core_umath_source())


@cache
def _ufunc_names() -> frozenset[str]:
    """Names of the fake ufuncs defined in ``_numpy_core_umath_source``."""
    return frozenset(
        re.findall(r"^\s*(\w+) = FakeUfunc\w*\(\)$", _numpy_core_umath_source(), re.M)
    )


# Methods of a ufunc that numpy also dispatches to ``__array_ufunc__``.
_UFUNC_METHODS = frozenset({"accumulate", "at", "outer", "reduce", "reduceat"})

# Options that numpy does not pass on to ``__array_ufunc__`` as operands.
_OPTIONS = frozenset(
    {"axis", "casting", "dtype", "initial", "keepdims", "order", "signature", "subok"}
)


def _bindings(node: nodes.Name) -> list[InferenceResult]:
    """The statements that may bind ``node`` in its scope, or else in its
    module.

    Cheaper than a lookup, for a check that runs on every call.
    """
    scope = node.scope()
    bindings = scope.locals.get(node.name)
    if bindings is None and scope is not node.root():
        bindings = node.root().locals.get(node.name)
    return bindings or []


def _looks_like_ufunc(node: nodes.NodeNG, follow_assignments: bool = True) -> bool:
    """Whether ``node`` looks like a ufunc: ``np.log``, or a name bound to one,
    such as ``log``, ``ln`` or ``f`` after ``from numpy import log``,
    ``from numpy import log as ln`` or ``f = np.log``.

    The inference tip checks that it really is one.
    """
    if isinstance(node, nodes.Attribute):
        return attribute_name_looks_like_numpy_member(_ufunc_names(), node)
    if not isinstance(node, nodes.Name):
        return False
    for stmt in _bindings(node):
        if isinstance(stmt, nodes.ImportFrom):
            module = (stmt.modname or "").split(".")[0]
            if module == "numpy" and stmt.real_name(node.name) in _ufunc_names():
                return True
        elif (
            follow_assignments
            and isinstance(stmt, nodes.AssignName)
            and isinstance(stmt.parent, nodes.Assign)
            and _looks_like_ufunc(stmt.parent.value, follow_assignments=False)
        ):
            return True
    return False


def _called_ufunc(node: nodes.Call) -> nodes.NodeNG | None:
    """The ufunc that ``node`` calls, as in ``np.log(...)``, or calls a method
    of, as in ``np.add.outer(...)``, if it looks like one.
    """
    func = node.func
    if (
        isinstance(func, nodes.Attribute)
        and func.attrname in _UFUNC_METHODS
        and _looks_like_ufunc(func.expr)
    ):
        return func.expr
    if _looks_like_ufunc(func):
        return func
    return None


def _looks_like_ufunc_call(node: nodes.Call) -> bool:
    return _called_ufunc(node) is not None


def _is_fake_ufunc(value: InferenceResult) -> bool:
    return (
        isinstance(value, bases.Instance)
        and value.name.startswith("FakeUfunc")
        and value.root().name.startswith("numpy")
    )


def _overrides_ufuncs(value: InferenceResult) -> bool:
    """Whether ``value`` takes over ufunc calls through ``__array_ufunc__``.

    A pandas ``Series`` does, for example: ``numpy.log(series)`` returns a
    ``Series``, not an ``ndarray``.
    """
    if not isinstance(value, bases.Instance):
        return False
    try:
        value.getattr("__array_ufunc__")
    except AttributeInferenceError:
        return False
    return True


def _infer_all(
    node: SuccessfulInferenceResult, context: InferenceContext | None
) -> list[InferenceResult]:
    """Every value ``node`` may take, or none if its inference fails."""
    # Infer on a copy, so that the default inference of the call, which runs
    # when this tip gives up, does not see these nodes as already inferred.
    try:
        return list(
            node.infer(context=context.clone() if context is not None else None)
        )
    except InferenceError:
        return []


def _operands(node: nodes.Call) -> Iterator[SuccessfulInferenceResult]:
    """The arguments of ``node`` that numpy checks for ``__array_ufunc__``.

    A ``Starred`` argument or a ``**`` keyword stands for unknown arguments.
    """
    yield from node.args
    for keyword in node.keywords:
        if keyword.arg is None:
            yield keyword
        elif keyword.arg == "out" and isinstance(keyword.value, nodes.Tuple):
            yield from keyword.value.elts
        elif keyword.arg not in _OPTIONS:
            yield keyword.value


def _operand_overrides_ufuncs(
    node: SuccessfulInferenceResult, context: InferenceContext | None
) -> bool | None:
    """Whether every value of ``node`` overrides ufuncs, or none does.

    ``None`` if only some of them may, or if some value is unknown: a name that
    cannot be inferred may well be a pandas ``Series``.
    """
    if isinstance(node, (nodes.Starred, nodes.Keyword)):
        return None
    values = _infer_all(node, context)
    if not values or any(isinstance(value, util.UninferableBase) for value in values):
        return None
    overrides = [_overrides_ufuncs(value) for value in values]
    if all(overrides):
        return True
    if any(overrides):
        return None
    return False


def infer_ufunc_call(
    node: nodes.Call, context: InferenceContext | None = None
) -> Iterator[InferenceResult]:
    """Infer a ufunc call that may dispatch to ``__array_ufunc__``.

    The fake ufuncs always return an ``ndarray``, but a ufunc called on an
    object that defines ``__array_ufunc__``, positionally, by keyword or through
    ``out``, returns whatever that method returns. So the call is Uninferable
    if an operand always overrides ufuncs. If an operand only may, because it
    has other possible values or cannot be inferred, the call is Uninferable
    or the ``ndarray`` of the default inference. Every other call keeps the
    default inference.
    """
    ufunc = _called_ufunc(node)
    assert ufunc is not None
    ufuncs = _infer_all(ufunc, context)
    if not ufuncs or not all(_is_fake_ufunc(value) for value in ufuncs):
        raise UseInferenceDefault

    may_override = False
    for operand in _operands(node):
        overrides = _operand_overrides_ufuncs(operand, context)
        if overrides:
            yield util.Uninferable
            return
        may_override = may_override or overrides is None
    if not may_override:
        raise UseInferenceDefault
    yield util.Uninferable
    # The default inference of the call, which gives the ``ndarray``.
    yield from node._infer(context=context)


def register(manager: AstroidManager) -> None:
    register_module_extender(manager, "numpy.core.umath", numpy_core_umath_transform)
    # NumPy 2.0 renamed numpy.core to numpy._core; keep both hooks.
    register_module_extender(manager, "numpy._core.umath", numpy_core_umath_transform)
    manager.register_transform(
        nodes.Call, inference_tip(infer_ufunc_call), _looks_like_ufunc_call
    )
