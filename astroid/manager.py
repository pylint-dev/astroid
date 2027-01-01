# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""astroid manager: avoid multiple astroid build of a same module when
possible by providing a class responsible to get astroid representation
from various source and using a cache of built modules)
"""

from __future__ import annotations

import collections
import os
import types
import zipimport
from collections.abc import Callable, Iterator, Sequence
from typing import TYPE_CHECKING, Any, ClassVar, Protocol

from astroid import nodes
from astroid.builder import AstroidBuilder, build_namespace_package_module
from astroid.context import InferenceContext, _invalidate_cache
from astroid.exceptions import AstroidBuildingError, AstroidImportError
from astroid.interpreter._import import spec, util
from astroid.modutils import (
    NoSourceFile,
    _cache_normalize_path_,
    _has_init,
    cached_os_listdir,
    cached_os_path_isfile,
    file_info_from_modpath,
    get_source_file,
    is_module_name_part_of_extension_package_whitelist,
    is_python_source,
    is_stdlib_module,
    is_stdlib_path,
    load_module_from_name,
    modpath_from_file,
)
from astroid.transforms import TransformVisitor
from astroid.typing import AstroidManagerBrain, InferenceResult, TransformFn

if TYPE_CHECKING:
    from astroid.transforms import _Predicate, _VisitedNodeT

ZIP_IMPORT_EXTS = (".zip", ".egg", ".whl", ".pyz", ".pyzw")


class _TransformRegistration(Protocol):
    """The signature of TransformVisitor.[un]register_transform."""

    def __call__(
        self,
        node_class: type[_VisitedNodeT],
        transform: TransformFn[_VisitedNodeT],
        predicate: _Predicate[_VisitedNodeT] | None = None,
    ) -> None: ...  # pragma: no cover


def safe_repr(obj: Any) -> str:
    try:
        return repr(obj)
    except Exception:  # pylint: disable=broad-except
        return "???"


def _is_same_file(first: str | None, second: str) -> bool:
    """Whether both paths lead to the same file, through a symbolic link or not."""
    if first is None:
        return False
    return first == second or os.path.realpath(first) == os.path.realpath(second)


class AstroidManager:
    """Responsible to build astroid from files or modules.

    Use the Borg (singleton) pattern.
    """

    name = "astroid loader"
    brain: ClassVar[AstroidManagerBrain] = {
        "astroid_cache": {},
        "_mod_file_cache": {},
        "_failed_import_hooks": [],
        "always_load_extensions": False,
        "optimize_ast": False,
        "max_inferable_values": 100,
        "extension_package_whitelist": set(),
        "module_denylist": set(),
        "_transform": TransformVisitor(),
        "prefer_stubs": False,
    }

    def __init__(self) -> None:
        # NOTE: cache entries are added by the [re]builder
        self.astroid_cache = AstroidManager.brain["astroid_cache"]
        self._mod_file_cache = AstroidManager.brain["_mod_file_cache"]
        self._failed_import_hooks = AstroidManager.brain["_failed_import_hooks"]
        self.extension_package_whitelist = AstroidManager.brain[
            "extension_package_whitelist"
        ]
        self.module_denylist = AstroidManager.brain["module_denylist"]
        self._transform = AstroidManager.brain["_transform"]
        self.prefer_stubs = AstroidManager.brain["prefer_stubs"]

    @property
    def always_load_extensions(self) -> bool:
        return AstroidManager.brain["always_load_extensions"]

    @always_load_extensions.setter
    def always_load_extensions(self, value: bool) -> None:
        AstroidManager.brain["always_load_extensions"] = value

    @property
    def optimize_ast(self) -> bool:
        return AstroidManager.brain["optimize_ast"]

    @optimize_ast.setter
    def optimize_ast(self, value: bool) -> None:
        AstroidManager.brain["optimize_ast"] = value

    @property
    def max_inferable_values(self) -> int:
        return AstroidManager.brain["max_inferable_values"]

    @max_inferable_values.setter
    def max_inferable_values(self, value: int) -> None:
        AstroidManager.brain["max_inferable_values"] = value

    @property
    def register_transform(self) -> _TransformRegistration:
        # This and unregister_transform below are exported for convenience
        return self._transform.register_transform

    @property
    def unregister_transform(self) -> _TransformRegistration:
        return self._transform.unregister_transform

    @property
    def builtins_module(self) -> nodes.Module:
        return self.astroid_cache["builtins"]

    @property
    def prefer_stubs(self) -> bool:
        return AstroidManager.brain["prefer_stubs"]

    @prefer_stubs.setter
    def prefer_stubs(self, value: bool) -> None:
        if value == self.prefer_stubs:
            return

        AstroidManager.brain["prefer_stubs"] = value
        self._drop_modules_with_changed_source()
        if self.astroid_cache is not AstroidManager.brain["astroid_cache"]:
            AstroidManager()._drop_modules_with_changed_source()
        self._invalidate_inference_caches()

    def _drop_modules_with_changed_source(self) -> None:
        """Drop the cached modules that ``prefer_stubs`` builds from another file.

        A module is kept when its name does not find that file. An extension
        module that is not loaded is built from its stub or left empty.
        """
        # TODO: Modules that depend on a dropped one are kept, since we only
        # know which file a module is built from.
        for modname, module in list(self.astroid_cache.items()):
            if self._has_changed_source(modname, module):
                del self.astroid_cache[modname]
        for (modname, _), found in self._mod_file_cache.items():
            if (
                isinstance(found, spec.ModuleSpec)
                and found.type == spec.ModuleType.C_EXTENSION
                and not self._can_load_extension(modname, found.location)
                and self._holds_previous_extension_build(modname, found.location)
            ):
                del self.astroid_cache[modname]

    def _has_changed_source(self, modname: str, module: nodes.Module) -> bool:
        if module.file_bytes is not None or not is_python_source(module.file):
            return False
        source = self._source_file(module.file)
        if source is None or source == module.file:
            return False
        try:
            found = self.file_from_module_name(modname, None)
        except AstroidImportError:
            return False
        return self._source_file(found.location) == source

    def _holds_previous_extension_build(
        self, modname: str, location: str | None
    ) -> bool:
        """Whether *modname* is cached as what the previous value built for it."""
        module = self.astroid_cache.get(modname)
        source = self._source_file(location)
        if module is None or source is None:
            return False
        if self.prefer_stubs:
            return module.file_bytes == b""
        return module.file_bytes is None and module.file == source

    def _source_file(self, filename: str | None) -> str | None:
        if filename is None:
            return None
        try:
            return get_source_file(filename, prefer_stubs=self.prefer_stubs)
        except NoSourceFile:
            return None

    @staticmethod
    def _invalidate_inference_caches() -> None:
        # pylint: disable-next=import-outside-toplevel
        from astroid.inference_tip import clear_inference_tip_cache

        clear_inference_tip_cache()
        _invalidate_cache()  # inference context cache
        nodes.ClassDef._metaclass_lookup_attribute.cache_clear()

    def visit_transforms(self, node: nodes.NodeNG) -> nodes.NodeNG:
        """Visit the transforms and apply them to the given *node*."""
        return self._transform.visit(node)

    def ast_from_file(
        self,
        filepath: str,
        modname: str | None = None,
        fallback: bool = True,
        source: bool = False,
    ) -> nodes.Module:
        """Given a module name, return the astroid object."""
        if modname is None:
            try:
                modname = ".".join(modpath_from_file(filepath))
            except ImportError:
                modname = filepath
        if (
            modname in self.astroid_cache
            and self.astroid_cache[modname].file == filepath
        ):
            return self.astroid_cache[modname]
        # Call get_source_file() only after a cache miss,
        # since it calls os.path.exists().
        try:
            filepath = get_source_file(
                filepath, include_no_ext=True, prefer_stubs=self.prefer_stubs
            )
            source = True
        except NoSourceFile:
            pass
        # Second attempt on the cache after get_source_file().
        cached = self.astroid_cache.get(modname)
        if cached is not None and _is_same_file(cached.file, filepath):
            return cached
        if source:
            try:
                return AstroidBuilder(self).file_build(filepath, modname)
            except RecursionError as e:
                e.add_note(
                    f"Astroid was unable to parse {filepath}.\n"
                    "From pylint, try: --init-hook='import sys; sys.setrecursionlimit(2000)' or higher.",
                )
                raise e
        if fallback and modname:
            return self.ast_from_module_name(modname)
        raise AstroidBuildingError("Unable to build an AST for {path}.", path=filepath)

    def ast_from_string(
        self, data: str, modname: str = "", filepath: str | None = None
    ) -> nodes.Module:
        """Given some source code as a string, return its corresponding astroid
        object.
        """
        return AstroidBuilder(self).string_build(data, modname, filepath)

    def _build_stub_module(self, modname: str) -> nodes.Module:
        return AstroidBuilder(self).string_build("", modname)

    def _build_namespace_module(
        self, modname: str, path: Sequence[str]
    ) -> nodes.Module:
        return build_namespace_package_module(modname, path)

    def _can_load_extension(self, modname: str, location: str | None) -> bool:
        if self.always_load_extensions:
            return True
        # Only trust a stdlib name that resolves to the stdlib itself.
        if (
            is_stdlib_module(modname)
            and location is not None
            and is_stdlib_path(location)
        ):
            return True
        return is_module_name_part_of_extension_package_whitelist(
            modname, self.extension_package_whitelist
        )

    def _ast_from_c_module(
        self, modname: str, found_spec: spec.ModuleSpec
    ) -> nodes.Module:
        if (
            found_spec.type == spec.ModuleType.C_EXTENSION
            and not self._can_load_extension(modname, found_spec.location)
        ):
            if not self.prefer_stubs or found_spec.location is None:
                return self._build_stub_module(modname)
            try:
                source = get_source_file(
                    found_spec.location, prefer_stubs=self.prefer_stubs
                )
            except NoSourceFile:
                return self._build_stub_module(modname)
            return AstroidBuilder(self).file_build(source, modname)
        try:
            named_module = load_module_from_name(modname)
        except Exception as e:
            raise AstroidImportError(
                "Loading {modname} failed with:\n{error}",
                modname=modname,
                path=found_spec.location,
            ) from e
        return self.ast_from_module(named_module, modname)

    def ast_from_module_name(  # noqa: C901
        self,
        modname: str | None,
        context_file: str | None = None,
        use_cache: bool = True,
    ) -> nodes.Module:
        """Given a module name, return the astroid object."""
        if modname is None:
            raise AstroidBuildingError("No module name given.")
        # Sometimes we don't want to use the cache. For example, when we're
        # importing a module with the same name as the file that is importing
        # we want to fallback on the import system to make sure we get the correct
        # module.
        if modname in self.module_denylist:
            raise AstroidImportError(f"Skipping ignored module {modname!r}")
        if modname in self.astroid_cache and use_cache:
            return self.astroid_cache[modname]
        if modname == "__main__":
            return self._build_stub_module(modname)
        if context_file:
            old_cwd = os.getcwd()
            os.chdir(os.path.dirname(context_file))
        try:
            found_spec = self.file_from_module_name(modname, context_file)
            if found_spec.type == spec.ModuleType.PY_ZIPMODULE:
                module = self.zip_import_data(found_spec.location)
                if module is not None:
                    return module

            elif found_spec.type in (
                spec.ModuleType.C_BUILTIN,
                spec.ModuleType.C_EXTENSION,
            ):
                return self._ast_from_c_module(modname, found_spec)

            elif found_spec.type == spec.ModuleType.PY_COMPILED:
                raise AstroidImportError(
                    "Unable to load compiled module {modname}.",
                    modname=modname,
                    path=found_spec.location,
                )

            elif found_spec.type == spec.ModuleType.PY_NAMESPACE:
                return self._build_namespace_module(
                    modname, found_spec.submodule_search_locations or []
                )
            elif found_spec.type == spec.ModuleType.PY_FROZEN:
                if found_spec.location is None:
                    return self._build_stub_module(modname)
                # For stdlib frozen modules we can determine the location and
                # can therefore create a module from the source file
                return self.ast_from_file(found_spec.location, modname, fallback=False)

            if found_spec.location is None:
                raise AstroidImportError(
                    "Can't find a file for module {modname}.", modname=modname
                )

            return self.ast_from_file(found_spec.location, modname, fallback=False)
        except AstroidBuildingError as e:
            for hook in self._failed_import_hooks:
                try:
                    return hook(modname)
                except AstroidBuildingError:
                    pass
            raise e
        finally:
            if context_file:
                os.chdir(old_cwd)

    def zip_import_data(self, filepath: str) -> nodes.Module | None:
        if zipimport is None:
            return None

        builder = AstroidBuilder(self)
        for ext in ZIP_IMPORT_EXTS:
            try:
                eggpath, resource = filepath.rsplit(ext + os.path.sep, 1)
            except ValueError:
                continue
            try:
                importer = zipimport.zipimporter(eggpath + ext)
                zmodname = resource.replace(os.path.sep, ".")
                if importer.is_package(resource):
                    zmodname = zmodname + ".__init__"
                module = builder.string_build(
                    importer.get_source(resource), zmodname, filepath
                )
                return module
            except Exception:  # pylint: disable=broad-except
                continue
        return None

    def file_from_module_name(
        self, modname: str, contextfile: str | None
    ) -> spec.ModuleSpec:
        cache_key = (modname, contextfile)
        try:
            cached = self._mod_file_cache[cache_key]
        except KeyError:
            try:
                module_spec = file_info_from_modpath(
                    modname.split("."), context_file=contextfile
                )
            except ImportError as e:
                error = AstroidImportError(
                    "Failed to import module {modname} with error:\n{error}.",
                    modname=modname,
                    # we remove the traceback here to save on memory usage (since these exceptions are cached)
                    error=e.with_traceback(None),
                )
                self._mod_file_cache[cache_key] = error
                raise error from None
            self._mod_file_cache[cache_key] = module_spec
            return module_spec
        if isinstance(cached, AstroidImportError):
            # we remove the traceback here to save on memory usage (since these exceptions are cached)
            raise cached.with_traceback(None)
        return cached

    def ast_from_module(
        self, module: types.ModuleType, modname: str | None = None
    ) -> nodes.Module:
        """Given an imported module, return the astroid object."""
        modname = modname or module.__name__
        if modname in self.astroid_cache:
            return self.astroid_cache[modname]
        try:
            # some builtin modules don't have __file__ attribute
            filepath = module.__file__
            if is_python_source(filepath):
                # Type is checked in is_python_source
                return self.ast_from_file(filepath, modname)  # type: ignore[arg-type]
        except AttributeError:
            pass

        return AstroidBuilder(self).module_build(module, modname)

    def ast_from_class(self, klass: type, modname: str | None = None) -> nodes.ClassDef:
        """Get astroid for the given class."""
        if modname is None:
            try:
                modname = klass.__module__
            except AttributeError as exc:
                raise AstroidBuildingError(
                    "Unable to get module for class {class_name}.",
                    cls=klass,
                    class_repr=safe_repr(klass),
                    modname=modname,
                ) from exc
        modastroid = self.ast_from_module_name(modname)
        ret = modastroid.getattr(klass.__name__)[0]
        assert isinstance(ret, nodes.ClassDef)
        return ret

    def infer_ast_from_something(
        self, obj: object, context: InferenceContext | None = None
    ) -> Iterator[InferenceResult]:
        """Infer astroid for the given class."""
        if hasattr(obj, "__class__") and not isinstance(obj, type):
            klass = obj.__class__
        elif isinstance(obj, type):
            klass = obj
        else:
            raise AstroidBuildingError(  # pragma: no cover
                "Unable to get type for {class_repr}.",
                cls=None,
                class_repr=safe_repr(obj),
            )
        try:
            modname = klass.__module__
        except AttributeError as exc:
            raise AstroidBuildingError(
                "Unable to get module for {class_repr}.",
                cls=klass,
                class_repr=safe_repr(klass),
            ) from exc
        except Exception as exc:
            raise AstroidImportError(
                "Unexpected error while retrieving module for {class_repr}:\n"
                "{error}",
                cls=klass,
                class_repr=safe_repr(klass),
            ) from exc
        try:
            name = klass.__name__
        except AttributeError as exc:
            raise AstroidBuildingError(
                "Unable to get name for {class_repr}:\n",
                cls=klass,
                class_repr=safe_repr(klass),
            ) from exc
        except Exception as exc:
            raise AstroidImportError(
                "Unexpected error while retrieving name for {class_repr}:\n{error}",
                cls=klass,
                class_repr=safe_repr(klass),
            ) from exc
        # take care, on living object __module__ is regularly wrong :(
        modastroid = self.ast_from_module_name(modname)
        if klass is obj:
            yield from modastroid.igetattr(name, context)
        else:
            for inferred in modastroid.igetattr(name, context):
                yield inferred.instantiate_class()

    def register_failed_import_hook(self, hook: Callable[[str], nodes.Module]) -> None:
        """Registers a hook to resolve imports that cannot be found otherwise.

        `hook` must be a function that accepts a single argument `modname` which
        contains the name of the module or package that could not be imported.
        If `hook` can resolve the import, must return a node of type `nodes.Module`,
        otherwise, it must raise `AstroidBuildingError`.
        """
        self._failed_import_hooks.append(hook)

    def cache_module(self, module: nodes.Module) -> None:
        """Cache a module if no module with the same name is known yet."""
        self.astroid_cache.setdefault(module.name, module)

    def bootstrap(self) -> None:
        """Bootstrap the required AST modules needed for the manager to work.

        The bootstrap usually involves building the AST for the builtins
        module, which is required by the rest of astroid to work correctly.
        """
        from astroid import raw_building  # pylint: disable=import-outside-toplevel

        raw_building._astroid_bootstrapping()

    def clear_cache(self) -> None:
        """Clear the underlying caches, bootstrap the builtins module and
        re-register transforms.
        """
        # import here because of cyclic imports
        # pylint: disable=import-outside-toplevel
        from astroid.brain.helpers import register_all_brains
        from astroid.builder import _CONSTANT_ROOTS, _extract_constant_node
        from astroid.interpreter._import.spec import (
            _find_spec,
            _is_setuptools_namespace,
        )
        from astroid.interpreter.objectmodel import ObjectModel
        from astroid.nodes._base_nodes import LookupMixIn

        self._invalidate_inference_caches()

        self.astroid_cache.clear()
        self._mod_file_cache.clear()

        # NB: not a new TransformVisitor()
        AstroidManager.brain["_transform"].transforms = collections.defaultdict(list)

        for lru_cache in (
            LookupMixIn.lookup,
            _cache_normalize_path_,
            _has_init,
            cached_os_listdir,
            cached_os_path_isfile,
            util.is_namespace,
            ObjectModel.attributes,
            _find_spec,
            _is_setuptools_namespace,
            _extract_constant_node,
        ):
            lru_cache.cache_clear()  # type: ignore[attr-defined]
        _CONSTANT_ROOTS.clear()

        for finder in spec._SPEC_FINDERS:
            finder.find_module.cache_clear()

        self.bootstrap()

        # Reload brain plugins. During initialisation this is done in astroid.manager.py
        register_all_brains(self)
