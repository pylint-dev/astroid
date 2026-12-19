# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from astroid.builder import AstroidBuilder
from astroid.exceptions import AstroidBuildingError, InferenceError
from astroid.manager import AstroidManager
from astroid.nodes import Assign, Const, List, Tuple
from astroid.nodes.scoped_nodes import Module

if TYPE_CHECKING:
    from astroid.nodes.node_ng import NodeNG


def build_extension_from_private_module(private_name: str) -> Module:
    """Build a module extender extension from a private module's definitions.

    Some public modules (``datetime``, ``collections.abc``, ``decimal``) are
    implemented by a private Python module (``_pydatetime``,
    ``_collections_abc``, ``_pydecimal``). Building the extension with a
    star import (``from _pydatetime import *``) leaves ``ImportFrom``
    bindings in the public module, so inference follows them into the
    private module and ``qname()`` leaks the private name (for example
    ``_pydatetime.datetime.utcnow``).

    Instead, reuse the manager-cached private module's own definition
    objects so the extension holds the real definitions;
    ``register_module_extender`` then reparents them into the public module
    and ``qname()`` reports the public name. Reusing the cached objects
    (rather than parsing a second copy) keeps a single identity for each
    definition: inference through the private module and through the
    public module returns the same node, which also matters on Python
    3.13+, where ``collections.abc`` is an alias of ``_collections_abc``
    and inference reaches the definitions through the private module.
    Locals are pruned to the private module's ``__all__`` plus
    underscore-prefixed names, so helpers used by method bodies stay
    resolvable after reparenting while unrelated imports do not leak into
    the public namespace.

    Falls back to the star-import build when the private module has no
    Python source available.
    """
    manager = AstroidManager()
    try:
        private_module = manager.ast_from_module_name(private_name)
    except AstroidBuildingError:
        private_module = None
    if private_module is None or not private_module.pure_python:
        return AstroidBuilder(manager).string_build(f"from {private_name} import *")
    public_names: set[str] = set()
    for stmt in private_module.body:
        if not isinstance(stmt, Assign):
            continue
        for target in stmt.targets:
            if getattr(target, "name", None) != "__all__":
                continue
            if isinstance(stmt.value, (List, Tuple)):
                public_names.update(
                    elt.value
                    for elt in stmt.value.elts
                    if isinstance(elt, Const) and isinstance(elt.value, str)
                )
    extension = Module(
        name=private_name,
        file=private_module.file,
        package=private_module.package,
        pure_python=True,
    )
    extension.locals = {
        name: objs
        for name, objs in private_module.locals.items()
        if name in public_names or name.startswith("_")
    }
    # The definition objects keep the private module as their parent here;
    # ``register_module_extender`` reparents them into the public module.
    # Not reparenting yet keeps this helper side-effect free for callers
    # that only inspect the extension.
    return extension


def register_module_extender(
    manager: AstroidManager, module_name: str, get_extension_mod: Callable[[], Module]
) -> None:
    def transform(node: Module) -> None:
        # The transform is registered with a predicate matching
        # ``module_name``; check again here so that calling the transform
        # directly on an unrelated module cannot steal the extension's
        # definitions by reparenting them into it.
        if node.name != module_name:
            return
        extension_module = get_extension_mod()
        for name, objs in extension_module.locals.items():
            node.locals[name] = objs
            for obj in objs:
                if obj.parent is extension_module or (
                    isinstance(obj.parent, Module)
                    and obj.parent.name == extension_module.name
                ):
                    obj.parent = node

    manager.register_transform(Module, transform, lambda n: n.name == module_name)


# pylint: disable-next=too-many-locals
def register_all_brains(manager: AstroidManager) -> None:
    from astroid.brain import (  # pylint: disable=import-outside-toplevel
        brain_argparse,
        brain_attrs,
        brain_boto3,
        brain_builtin_inference,
        brain_collections,
        brain_crypt,
        brain_ctypes,
        brain_curses,
        brain_dataclasses,
        brain_datetime,
        brain_dateutil,
        brain_decimal,
        brain_functools,
        brain_gi,
        brain_hashlib,
        brain_http,
        brain_hypothesis,
        brain_io,
        brain_mechanize,
        brain_multiprocessing,
        brain_namedtuple_enum,
        brain_numpy_core_einsumfunc,
        brain_numpy_core_fromnumeric,
        brain_numpy_core_function_base,
        brain_numpy_core_multiarray,
        brain_numpy_core_numeric,
        brain_numpy_core_numerictypes,
        brain_numpy_core_umath,
        brain_numpy_dtypes,
        brain_numpy_ma,
        brain_numpy_ndarray,
        brain_numpy_random_mtrand,
        brain_pathlib,
        brain_pkg_resources,
        brain_pytest,
        brain_qt,
        brain_random,
        brain_re,
        brain_regex,
        brain_responses,
        brain_scipy_signal,
        brain_signal,
        brain_six,
        brain_sqlalchemy,
        brain_ssl,
        brain_statistics,
        brain_string,
        brain_subprocess,
        brain_threading,
        brain_type,
        brain_typing,
        brain_unittest,
        brain_uuid,
    )

    brain_argparse.register(manager)
    brain_attrs.register(manager)
    brain_boto3.register(manager)
    brain_builtin_inference.register(manager)
    brain_collections.register(manager)
    brain_crypt.register(manager)
    brain_ctypes.register(manager)
    brain_curses.register(manager)
    brain_dataclasses.register(manager)
    brain_datetime.register(manager)
    brain_dateutil.register(manager)
    brain_decimal.register(manager)
    brain_functools.register(manager)
    brain_gi.register(manager)
    brain_hashlib.register(manager)
    brain_http.register(manager)
    brain_hypothesis.register(manager)
    brain_io.register(manager)
    brain_mechanize.register(manager)
    brain_multiprocessing.register(manager)
    brain_namedtuple_enum.register(manager)
    brain_numpy_core_einsumfunc.register(manager)
    brain_numpy_core_fromnumeric.register(manager)
    brain_numpy_core_function_base.register(manager)
    brain_numpy_core_multiarray.register(manager)
    brain_numpy_core_numerictypes.register(manager)
    brain_numpy_core_umath.register(manager)
    brain_numpy_random_mtrand.register(manager)
    brain_numpy_dtypes.register(manager)
    brain_numpy_ma.register(manager)
    brain_numpy_ndarray.register(manager)
    brain_numpy_core_numeric.register(manager)
    brain_pathlib.register(manager)
    brain_pkg_resources.register(manager)
    brain_pytest.register(manager)
    brain_qt.register(manager)
    brain_random.register(manager)
    brain_re.register(manager)
    brain_regex.register(manager)
    brain_responses.register(manager)
    brain_scipy_signal.register(manager)
    brain_signal.register(manager)
    brain_six.register(manager)
    brain_sqlalchemy.register(manager)
    brain_ssl.register(manager)
    brain_statistics.register(manager)
    brain_string.register(manager)
    brain_subprocess.register(manager)
    brain_threading.register(manager)
    brain_type.register(manager)
    brain_typing.register(manager)
    brain_unittest.register(manager)
    brain_uuid.register(manager)


def is_class_var(node: NodeNG) -> bool:
    """Return True if node is a ClassVar, with or without subscripting."""
    try:
        inferred = next(node.infer())
    except (InferenceError, StopIteration):
        return False

    return getattr(inferred, "name", "") == "ClassVar"
