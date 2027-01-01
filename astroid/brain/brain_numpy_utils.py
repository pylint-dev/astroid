# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Different utilities for the numpy brains."""

from __future__ import annotations

from functools import lru_cache
from importlib import metadata
from typing import TYPE_CHECKING

from astroid import nodes
from astroid.builder import extract_node
from astroid.context import InferenceContext

if TYPE_CHECKING:
    from collections.abc import Iterator

    from astroid.typing import InferenceResult

# Class subscript is available in numpy starting with version 1.20.0
NUMPY_VERSION_TYPE_HINTS_SUPPORT = ("1", "20", "0")


def numpy_supports_type_hints() -> bool:
    """Returns True if numpy supports type hints."""
    np_ver = _get_numpy_version()
    return np_ver and np_ver > NUMPY_VERSION_TYPE_HINTS_SUPPORT


def numpy_version_2_or_later() -> bool:
    """Returns True if the installed numpy is version 2 or later."""
    try:
        return int(_get_numpy_version()[0]) >= 2
    except ValueError:
        return False


@lru_cache
def _get_numpy_version() -> tuple[str, str, str]:
    """
    Return the numpy version number if numpy is installed.

    Otherwise returns ('0', '0', '0'). Read from the package metadata rather
    than by importing numpy, which may resolve to the analysed code.
    """
    try:
        return tuple(metadata.version("numpy").split("."))
    except metadata.PackageNotFoundError:
        return ("0", "0", "0")


def infer_numpy_name(
    sources: dict[str, str], node: nodes.Name, context: InferenceContext | None = None
) -> Iterator[InferenceResult]:
    extracted_node = extract_node(sources[node.name])
    return extracted_node.infer(context=context)


def infer_numpy_attribute(
    sources: dict[str, str],
    node: nodes.Attribute,
    context: InferenceContext | None = None,
) -> Iterator[InferenceResult]:
    extracted_node = extract_node(sources[node.attrname])
    return extracted_node.infer(context=context)


def _is_a_numpy_module(node: nodes.Name) -> bool:
    """
    Returns True if the node is a representation of a numpy module.

    For example in :
        import numpy as np
        x = np.linspace(1, 2)
    The node <Name.np> is a representation of the numpy module.

    :param node: node to test
    :return: True if the node is a representation of the numpy module.
    """
    module_nickname = node.name
    potential_import_target = [
        x for x in node.lookup(module_nickname)[1] if isinstance(x, nodes.Import)
    ]
    return any(
        ("numpy", module_nickname) in target.names or ("numpy", None) in target.names
        for target in potential_import_target
    )


def _is_imported_from_numpy(node: nodes.Name) -> bool:
    """
    Returns True if the Name node is bound by an unaliased ``from numpy import``.

    For example in :
        from numpy import where
        x = where(cond, 0, 1)
    the node <Name.where> is the numpy member.
    """
    return any(
        isinstance(stmt, nodes.ImportFrom)
        and (stmt.modname == "numpy" or stmt.modname.startswith("numpy."))
        and (node.name, None) in stmt.names
        for stmt in node.lookup(node.name)[1]
    )


def member_name_looks_like_numpy_member(
    member_names: frozenset[str], node: nodes.Name
) -> bool:
    """
    Returns True if the Name node's name matches a member name from numpy
    """
    return node.name in member_names and (
        node.root().name.startswith("numpy") or _is_imported_from_numpy(node)
    )


def attribute_name_looks_like_numpy_member(
    member_names: frozenset[str], node: nodes.Attribute
) -> bool:
    """
    Returns True if the Attribute node's name matches a member name from numpy
    """
    return (
        node.attrname in member_names
        and isinstance(node.expr, nodes.Name)
        and _is_a_numpy_module(node.expr)
    )
