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
from astroid.typing import InferenceResult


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


def _looks_like_ufunc_call(node: nodes.Call) -> bool:
    """Whether ``node`` looks like ``np.log(...)`` or ``log(...)``, with ``log``
    imported from numpy.
    """
    func = node.func
    if isinstance(func, nodes.Attribute):
        return attribute_name_looks_like_numpy_member(_ufunc_names(), func)
    if isinstance(func, nodes.Name) and func.name in _ufunc_names():
        return any(
            isinstance(stmt, nodes.ImportFrom)
            and (stmt.modname or "").split(".")[0] == "numpy"
            for stmt in func.lookup(func.name)[1]
        )
    return False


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


def _clone(context: InferenceContext | None) -> InferenceContext | None:
    # Infer on a copy, so that the default inference of the call, which runs
    # when this tip gives up, does not see these nodes as already inferred.
    return context.clone() if context is not None else None


def infer_ufunc_call(
    node: nodes.Call, context: InferenceContext | None = None
) -> Iterator[util.UninferableBase]:
    """Infer a ufunc call on an object that overrides ufuncs as Uninferable.

    The fake ufuncs always return an ``ndarray``, but a ufunc called on an
    object that defines ``__array_ufunc__`` returns whatever that method
    returns. Fall back to the fake ufunc for every other call.
    """
    try:
        funcs = list(node.func.infer(context=_clone(context)))
    except InferenceError as exc:
        raise UseInferenceDefault from exc
    if not funcs or not all(_is_fake_ufunc(func) for func in funcs):
        raise UseInferenceDefault

    for arg in node.args:
        try:
            values = list(arg.infer(context=_clone(context)))
        except InferenceError:
            continue
        if any(_overrides_ufuncs(value) for value in values):
            return iter([util.Uninferable])
    raise UseInferenceDefault


def register(manager: AstroidManager) -> None:
    register_module_extender(manager, "numpy.core.umath", numpy_core_umath_transform)
    # NumPy 2.0 renamed numpy.core to numpy._core; keep both hooks.
    register_module_extender(manager, "numpy._core.umath", numpy_core_umath_transform)
    manager.register_transform(
        nodes.Call, inference_tip(infer_ufunc_call), _looks_like_ufunc_call
    )
