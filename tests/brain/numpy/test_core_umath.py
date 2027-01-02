# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

import unittest

try:
    import numpy  # pylint: disable=unused-import

    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

from astroid import bases, builder, nodes, util
from astroid.brain.brain_numpy_core_umath import _looks_like_ufunc_call
from astroid.brain.brain_numpy_utils import numpy_version_2_or_later


@unittest.skipUnless(HAS_NUMPY, "This test requires the numpy library.")
class NumpyBrainCoreUmathTest(unittest.TestCase):
    """Test of all members of numpy.core.umath module."""

    one_arg_ufunc = (
        "arccos",
        "arccosh",
        "arcsin",
        "arcsinh",
        "arctan",
        "arctanh",
        "cbrt",
        "conj",
        "conjugate",
        "cosh",
        "deg2rad",
        "degrees",
        "exp2",
        "expm1",
        "fabs",
        "frexp",
        "isfinite",
        "isinf",
        "log",
        "log1p",
        "log2",
        "logical_not",
        "modf",
        "negative",
        "positive",
        "rad2deg",
        "radians",
        "reciprocal",
        "rint",
        "sign",
        "signbit",
        "spacing",
        "square",
        "tan",
        "tanh",
        "trunc",
    )

    two_args_ufunc = (
        "add",
        "bitwise_and",
        "bitwise_or",
        "bitwise_xor",
        "copysign",
        "divide",
        "divmod",
        "equal",
        "float_power",
        "floor_divide",
        "fmax",
        "fmin",
        "fmod",
        "gcd",
        "greater",
        "heaviside",
        "hypot",
        "lcm",
        "ldexp",
        "left_shift",
        "less",
        "logaddexp",
        "logaddexp2",
        "logical_and",
        "logical_or",
        "logical_xor",
        "maximum",
        "minimum",
        "multiply",
        "nextafter",
        "not_equal",
        "power",
        "remainder",
        "right_shift",
        "subtract",
        "true_divide",
    )

    all_ufunc = one_arg_ufunc + two_args_ufunc

    constants = ("e", "euler_gamma")

    def _inferred_numpy_attribute(self, func_name):
        node = builder.extract_node(f"""
        import numpy.core.umath as tested_module
        func = tested_module.{func_name:s}
        func""")
        return next(node.infer())

    def test_numpy_core_umath_constants(self):
        """Test that constants have Const type."""
        for const in self.constants:
            with self.subTest(const=const):
                inferred = self._inferred_numpy_attribute(const)
                self.assertIsInstance(inferred, nodes.Const)

    def test_numpy_core_umath_constants_values(self):
        """Test the values of the constants."""
        exact_values = {"e": 2.718281828459045, "euler_gamma": 0.5772156649015329}
        for const in self.constants:
            with self.subTest(const=const):
                inferred = self._inferred_numpy_attribute(const)
                self.assertEqual(inferred.value, exact_values[const])

    def test_numpy_core_umath_functions(self):
        """Test that functions have FunctionDef type."""
        for func in self.all_ufunc:
            with self.subTest(func=func):
                inferred = self._inferred_numpy_attribute(func)
                self.assertIsInstance(inferred, bases.Instance)

    def test_numpy_core_umath_functions_one_arg(self):
        """Test the arguments names of functions."""
        exact_arg_names = [
            "self",
            "x",
            "out",
            "where",
            "casting",
            "order",
            "dtype",
            "subok",
        ]
        for func in self.one_arg_ufunc:
            with self.subTest(func=func):
                inferred = self._inferred_numpy_attribute(func)
                self.assertEqual(
                    inferred.getattr("__call__")[0].argnames(), exact_arg_names
                )

    def test_numpy_core_umath_functions_two_args(self):
        """Test the arguments names of functions."""
        exact_arg_names = [
            "self",
            "x1",
            "x2",
            "out",
            "where",
            "casting",
            "order",
            "dtype",
            "subok",
        ]
        for func in self.two_args_ufunc:
            with self.subTest(func=func):
                inferred = self._inferred_numpy_attribute(func)
                self.assertEqual(
                    inferred.getattr("__call__")[0].argnames(), exact_arg_names
                )

    def test_numpy_core_umath_functions_kwargs_default_values(self):
        """Test the default values for keyword arguments."""
        exact_kwargs_default_values = [None, True, "same_kind", "K", None, True]
        for func in self.one_arg_ufunc + self.two_args_ufunc:
            with self.subTest(func=func):
                inferred = self._inferred_numpy_attribute(func)
                default_args_values = [
                    default.value
                    for default in inferred.getattr("__call__")[0].args.defaults
                ]
                self.assertEqual(default_args_values, exact_kwargs_default_values)

    def _inferred_numpy_func_call(self, func_name, *func_args):
        node = builder.extract_node(f"""
        import numpy as np
        func = np.{func_name:s}
        func()
        """)
        return node.infer()

    def test_numpy_core_umath_functions_return_type(self):
        """Test that functions which should return a ndarray do return it."""
        ndarray_returning_func = [
            f for f in self.all_ufunc if f not in ("frexp", "modf")
        ]
        for func_ in ndarray_returning_func:
            with self.subTest(typ=func_):
                inferred_values = list(self._inferred_numpy_func_call(func_))
                self.assertTrue(
                    len(inferred_values) == 1,
                    msg=f"Too much inferred values ({inferred_values[-1].pytype()}) for {func_:s}",
                )
                self.assertTrue(
                    inferred_values[0].pytype() == ".ndarray",
                    msg=f"Illicit type for {func_:s} ({inferred_values[-1].pytype()})",
                )

    def test_numpy_core_umath_functions_return_type_tuple(self):
        """Test that functions which should return a pair of ndarray do return it."""
        ndarray_returning_func = ("frexp", "modf")

        for func_ in ndarray_returning_func:
            with self.subTest(typ=func_):
                inferred_values = list(self._inferred_numpy_func_call(func_))
                self.assertTrue(
                    len(inferred_values) == 1,
                    msg=f"Too much inferred values ({inferred_values}) for {func_:s}",
                )
                self.assertTrue(
                    inferred_values[-1].pytype() == "builtins.tuple",
                    msg=f"Illicit type for {func_:s} ({inferred_values[-1].pytype()})",
                )
                self.assertTrue(
                    len(inferred_values[0].elts) == 2,
                    msg=f"{func_} should return a pair of values. That's not the case.",
                )
                for array in inferred_values[-1].elts:
                    effective_infer = [m.pytype() for m in array.inferred()]
                    self.assertTrue(
                        ".ndarray" in effective_infer,
                        msg=(
                            f"Each item in the return of {func_} should be inferred"
                            f" as a ndarray and not as {effective_infer}"
                        ),
                    )

    def test_numpy_core_umath_functions_array_ufunc_override(self):
        """A ufunc called on an object that defines ``__array_ufunc__`` is not
        inferred as an ndarray, since that object chooses what is returned.
        """
        node = builder.extract_node("""
        import numpy as np
        from numpy import log

        class Series:
            def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
                return Series()

        np.log(Series()) #@
        np.add(1.0, Series()) #@
        log(Series()) #@
        np.add(np.ndarray([0, 0]), 1.0) #@
        """)
        for call in node[:3]:
            with self.subTest(call=call.as_string()):
                self.assertEqual(list(call.infer()), [util.Uninferable])
        inferred_values = list(node[3].infer())
        self.assertEqual(len(inferred_values), 1)
        self.assertEqual(inferred_values[0].pytype(), ".ndarray")

    def test_numpy_core_umath_function_name_not_from_numpy(self):
        """A function that only shares its name with a ufunc is inferred as usual."""
        node = builder.extract_node("""
        class Series:
            def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
                return Series()

        def log(value):
            return 42

        log(Series()) #@
        """)
        inferred_values = list(node.infer())
        self.assertEqual(len(inferred_values), 1)
        self.assertEqual(inferred_values[0].value, 42)

    def test_numpy_core_umath_functions_array_ufunc_override_fallback(self):
        """A call that cannot pass an instance overriding ufuncs to a fake ufunc
        keeps the default inference.
        """
        node = builder.extract_node("""
        import numpy as np

        class Series:
            def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
                return Series()

        def func(dtype):
            np.log(1.0, dtype=dtype) #@

        np.log(Series) #@
        np.add.reduce([1.0, 2.0]) #@
        """)
        for call in node:
            with self.subTest(call=call.as_string()):
                inferred_values = list(call.infer())
                self.assertEqual(len(inferred_values), 1)
                self.assertEqual(inferred_values[0].pytype(), ".ndarray")

    def test_numpy_core_umath_functions_maybe_array_ufunc_override(self):
        """A ufunc called on an operand that may override ufuncs is inferred as
        Uninferable, and as the ndarray of the default inference.
        """
        node = builder.extract_node("""
        import numpy as np

        class Series:
            def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
                return Series()

        def func(value, condition, args, kwargs):
            np.log(value) #@
            np.log(Series() if condition else 1.0) #@
            np.add(*args) #@
            np.log(1.0, **kwargs) #@

        np.log(undefined_name) #@
        np.log(np.log1p(Series())) #@
        np.add(*[Series(), 1.0]) #@
        """)
        for call in node:
            with self.subTest(call=call.as_string()):
                inferred_values = list(call.infer())
                self.assertEqual(len(inferred_values), 2)
                self.assertIs(inferred_values[0], util.Uninferable)
                self.assertEqual(inferred_values[1].pytype(), ".ndarray")

    def test_numpy_core_umath_functions_array_ufunc_override_keywords(self):
        """Keyword operands, including ``out`` and ``where``, dispatch to
        ``__array_ufunc__`` too.
        """
        node = builder.extract_node("""
        import numpy as np

        class Series:
            def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
                return Series()

        np.log(x=Series()) #@
        np.log(1.0, out=Series()) #@
        np.log(1.0, out=(Series(),)) #@
        np.log(1.0, where=Series()) #@
        """)
        for call in node:
            with self.subTest(call=call.as_string()):
                self.assertEqual(list(call.infer()), [util.Uninferable])

    def test_numpy_core_umath_functions_array_ufunc_override_aliases(self):
        """A ufunc imported under another name or assigned to a name dispatches
        to ``__array_ufunc__`` too.
        """
        node = builder.extract_node("""
        import numpy as np
        from numpy import log as ln

        class Series:
            def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
                return Series()

        f = np.log
        g = ln
        ln(Series()) #@
        f(Series()) #@
        g(Series()) #@
        """)
        for call in node:
            with self.subTest(call=call.as_string()):
                self.assertEqual(list(call.infer()), [util.Uninferable])

    def test_numpy_core_umath_functions_not_followed_aliases(self):
        """Calls through names that are not bound to a ufunc, or only through
        another assignment, do not get the ufunc inference tip.
        """
        node = builder.extract_node("""
        import numpy as np
        from numpy import array as arr
        from math import log as ln

        f = np.log
        g = f
        h = len

        def func(log):
            log(1.0) #@

        arr(1.0) #@
        ln(1.0) #@
        g(1.0) #@
        h(1.0) #@
        """)
        for call in node:
            with self.subTest(call=call.as_string()):
                self.assertFalse(_looks_like_ufunc_call(call))

    def test_numpy_core_umath_functions_array_ufunc_override_methods(self):
        """Ufunc methods dispatch to ``__array_ufunc__`` too."""
        node = builder.extract_node("""
        import numpy as np

        class Series:
            def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
                return Series()

            def outer(self, other):
                return 42

        np.add.accumulate(Series()) #@
        np.add.outer(Series(), Series()) #@
        add = np.add
        add.reduce(Series()) #@
        Series().outer(Series()) #@
        """)
        for call in node[:3]:
            with self.subTest(call=call.as_string()):
                self.assertEqual(list(call.infer()), [util.Uninferable])
        self.assertEqual(node[3].inferred()[0].value, 42)

    def test_numpy_core_umath_function_name_maybe_not_from_numpy(self):
        """A name that may be bound to something other than a ufunc keeps the
        default inference, which gives every possible value.
        """
        node = builder.extract_node("""
        try:
            from numpy import log
        except ImportError:
            def log(value):
                return 42

        class Series:
            def __array_ufunc__(self, ufunc, method, *inputs, **kwargs):
                return Series()

        log(Series()) #@
        """)
        inferred_values = list(node.infer())
        self.assertEqual(len(inferred_values), 2)
        self.assertEqual(inferred_values[0].pytype(), ".ndarray")
        self.assertEqual(inferred_values[1].value, 42)

    @unittest.skipUnless(
        HAS_NUMPY and numpy_version_2_or_later(),
        "This test requires the numpy library with version 2 or later.",
    )
    def test_numpy_core_umath_numpy_2_ufuncs(self):
        """Test that ufuncs added in NumPy 2.0 are inferred."""
        for func_ in ("bitwise_count", "vecdot"):
            with self.subTest(func=func_):
                inferred_values = list(self._inferred_numpy_func_call(func_))
                self.assertTrue(len(inferred_values) == 1)
                self.assertTrue(inferred_values[0].pytype() == ".ndarray")
