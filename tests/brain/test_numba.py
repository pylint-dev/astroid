# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

from unittest.mock import patch

from astroid import MANAGER, bases, extract_node, nodes


def test_prange_call() -> None:
    # Model Numba's implementation without requiring Numba in the test suite.
    with patch.dict(MANAGER.astroid_cache):
        call = extract_node(
            """
            class prange:
                def __new__(cls, *args):
                    return range(*args)

            parallel_range = prange
            parallel_range(1, 10, 2)
            """,
            module_name="numba.misc.special",
        )
        assert isinstance(call, nodes.Call)
        assert next(call.func.infer()).qname() == "numba.misc.special.prange"
        result = next(call.infer())
        assert isinstance(result, bases.Instance)
        assert result.qname() == "builtins.range"


def test_unrelated_prange() -> None:
    call = extract_node("""
        class prange:
            pass

        prange()
        """)
    assert isinstance(call, nodes.Call)
    result = next(call.infer())
    assert isinstance(result, bases.Instance)
    assert result.name == "prange"
