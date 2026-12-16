# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

from __future__ import annotations

import pathlib
import sys
from collections.abc import Sequence
from functools import lru_cache
from importlib._bootstrap_external import _NamespacePath  # type: ignore[attr-defined]
from importlib.machinery import ModuleSpec, NamespaceLoader, PathFinder
from importlib.util import _find_spec_from_path  # type: ignore[attr-defined]

from astroid.const import IS_PYPY


def _find_spec_in_path(modname: str, path: Sequence[str]) -> ModuleSpec | None:
    """Find the spec of modname in path only.

    Unlike _find_spec_from_path(), this does not return the spec of an imported
    module of the same name, and unlike PathFinder.find_spec(), a namespace
    package does not need its parent package to be imported.
    """
    spec: ModuleSpec = PathFinder._get_spec(modname, path)  # type: ignore[attr-defined]
    if spec.loader is None and not spec.submodule_search_locations:
        return None
    return spec


@lru_cache(maxsize=4096)
def is_namespace(modname: str, path: str | None = None) -> bool:
    """Tell whether modname is a namespace package.

    When path is given, modname is searched from that directory instead of
    sys.path, so that a namespace package that also exists in site-packages is
    still recognised from the directory it is resolved from.
    """
    from astroid.modutils import (  # pylint: disable=import-outside-toplevel
        EXT_LIB_DIRS,
        STD_LIB_DIRS,
    )

    STD_AND_EXT_LIB_DIRS = STD_LIB_DIRS.union(EXT_LIB_DIRS)

    if path is None and modname in sys.builtin_module_names:
        return False

    # setuptools' distutils shim answers find_spec("distutils") by importing
    # setuptools, and distutils is never a namespace package, so don't ask.
    if modname.partition(".")[0] == "distutils":
        return False

    found_spec = None

    # find_spec() attempts to import parent packages when given dotted paths.
    # That's unacceptable here, so we fallback to _find_spec_from_path(), which does
    # not, but requires instead that each single parent ('astroid', 'nodes', etc.)
    # be specced from left to right.
    processed_components = []
    last_submodule_search_locations: list[str] | _NamespacePath | None = (
        None if path is None else [path]
    )
    for component in modname.split("."):
        processed_components.append(component)
        working_modname = ".".join(processed_components)
        try:
            # Both the modname and the path are built iteratively, with the
            # path (e.g. ['a', 'a/b', 'a/b/c']) lagging the modname by one
            if path is None:
                found_spec = _find_spec_from_path(
                    working_modname, path=last_submodule_search_locations
                )
            else:
                # Only what path holds counts, not a module of the same name
                # that is builtin or already imported.
                assert last_submodule_search_locations is not None
                found_spec = _find_spec_in_path(
                    working_modname, last_submodule_search_locations
                )
        except AttributeError:
            return False
        except ValueError:
            if modname == "__main__":
                return False
            try:
                # .pth files will be on sys.modules
                # __spec__ is set inconsistently on PyPy so we can't really on the heuristic here
                # See: https://foss.heptapod.net/pypy/pypy/-/issues/3736
                # Check first fragment of modname, e.g. "astroid", not "astroid.interpreter"
                # because of cffi's behavior
                # See: https://github.com/pylint-dev/astroid/issues/1776
                mod = sys.modules[processed_components[0]]
                return (
                    mod.__spec__ is None
                    and getattr(mod, "__file__", None) is None
                    and hasattr(mod, "__path__")
                    and not IS_PYPY
                )
            except KeyError:
                return False
            except AttributeError:
                # Workaround for "py" module
                # https://github.com/pytest-dev/apipkg/issues/13
                return False
        # PY314: When dropping support for 3.14, replace with just
        # except ModuleNotFoundError:
        except (KeyError, ModuleNotFoundError):
            # Intermediate steps might raise ModuleNotFoundError
            # For tree a > b > c.py
            # >>> from importlib.machinery import PathFinder
            # >>> PathFinder.find_spec('a.b', ['a'])
            # KeyError: 'a'

            # Repair last_submodule_search_locations
            if last_submodule_search_locations:
                last_item = last_submodule_search_locations[-1]
                # e.g. for failure example above, add 'a/b' and keep going
                # so that find_spec('a.b.c', path=['a', 'a/b']) succeeds
                assumed_location = pathlib.Path(last_item) / component
                last_submodule_search_locations.append(str(assumed_location))
            continue

        # Update last_submodule_search_locations for next iteration
        if found_spec and found_spec.submodule_search_locations:
            # But immediately return False if we can detect we are in stdlib
            # or external lib (e.g site-packages)
            if any(
                any(
                    str(location).startswith(lib_dir)
                    for lib_dir in STD_AND_EXT_LIB_DIRS
                )
                for location in found_spec.submodule_search_locations
            ):
                return False
            last_submodule_search_locations = found_spec.submodule_search_locations

    return (
        found_spec is not None
        and found_spec.submodule_search_locations is not None
        and found_spec.origin is None
        and (
            found_spec.loader is None or isinstance(found_spec.loader, NamespaceLoader)
        )
    )
