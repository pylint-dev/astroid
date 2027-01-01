# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Astroid hooks for Numba."""

from astroid import nodes
from astroid.manager import AstroidManager


def register(manager: AstroidManager) -> None:
    def transform_prange(node: nodes.ClassDef) -> None:
        # prange.__new__ returns range(*args). Delegate only calls so that
        # prange itself remains a distinct class.
        range_class = manager.builtins_module["range"]
        assert isinstance(range_class, nodes.ClassDef)
        node.infer_call_result = range_class.infer_call_result  # type: ignore[method-assign]

    manager.register_transform(
        nodes.ClassDef,
        transform_prange,
        lambda node: node.name == "prange"
        and node.qname() == "numba.misc.special.prange",
    )
