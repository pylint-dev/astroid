# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

import importlib.machinery
import os
import re
import sys
import tempfile
import time
import types
import unittest
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import pytest

import astroid
from astroid import manager, nodes, test_utils
from astroid.const import IS_JYTHON, IS_PYPY, PY312_PLUS
from astroid.exceptions import (
    AstroidBuildingError,
    AstroidImportError,
    AttributeInferenceError,
)
from astroid.interpreter._import import spec, util
from astroid.modutils import EXT_LIB_DIRS, module_in_path
from astroid.nodes import Const
from astroid.nodes.scoped_nodes import ClassDef, Module

from . import resources


def _get_file_from_object(obj) -> str:
    if IS_JYTHON:
        return obj.__file__.split("$py.class")[0] + ".py"
    return obj.__file__


_NSPKG_PTH_PARTS_RE = re.compile(r"\*\(([^)]+)\)")


def _parse_pth_package_parts(line: str) -> tuple[str, ...]:
    """Extract the namespace package tuple from a setuptools nspkg .pth line."""
    match = _NSPKG_PTH_PARTS_RE.search(line)
    if not match:
        return ()
    parts = []
    for token in match.group(1).split(","):
        token = token.strip().strip("'\"")
        if token:
            parts.append(token)
    return tuple(parts)


def _load_namespace_package_pth(pth: str) -> None:
    """Apply a setuptools-style namespace package .pth fixture without exec().

    Each non-comment line in the fixture wires up one namespace package by
    appending a directory under `resources.RESOURCE_PATH` to that package's
    ``__path__``. We parse the package tuple out of the line and replay the
    same effect here.
    """
    sitedir = str(resources.RESOURCE_PATH)
    with (resources.RESOURCE_PATH / pth).open(encoding="utf-8") as pth_file:
        for raw_line in pth_file:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = _parse_pth_package_parts(line)
            if not parts:
                continue
            package_name = ".".join(parts)
            package_path = os.path.join(sitedir, *parts)
            if os.path.exists(os.path.join(package_path, "__init__.py")):
                continue
            module = sys.modules.setdefault(
                package_name, types.ModuleType(package_name)
            )
            mod_path = module.__dict__.setdefault("__path__", [])
            if package_path not in mod_path:
                mod_path.append(package_path)


class AstroidManagerTest(resources.SysPathSetup, unittest.TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.manager = test_utils.brainless_manager()
        self.manager.clear_cache()

    def test_ast_from_file(self) -> None:
        filepath = unittest.__file__
        ast = self.manager.ast_from_file(filepath)
        self.assertEqual(ast.name, "unittest")
        self.assertIn("unittest", self.manager.astroid_cache)

    def test_ast_from_file_cache(self) -> None:
        filepath = unittest.__file__
        self.manager.ast_from_file(filepath)
        ast = self.manager.ast_from_file("unhandledName", "unittest")
        self.assertEqual(ast.name, "unittest")
        self.assertIn("unittest", self.manager.astroid_cache)

    def test_ast_from_file_astro_builder(self) -> None:
        filepath = unittest.__file__
        ast = self.manager.ast_from_file(filepath, None, True, True)
        self.assertEqual(ast.name, "unittest")
        self.assertIn("unittest", self.manager.astroid_cache)

    def test_ast_from_file_name_astro_builder_exception(self) -> None:
        self.assertRaises(
            AstroidBuildingError, self.manager.ast_from_file, "unhandledName"
        )

    def test_ast_from_string(self) -> None:
        filepath = unittest.__file__
        dirname = os.path.dirname(filepath)
        modname = os.path.basename(dirname)
        with open(filepath, encoding="utf-8") as file:
            data = file.read()
            ast = self.manager.ast_from_string(data, modname, filepath)
            self.assertEqual(ast.name, "unittest")
            self.assertEqual(ast.file, filepath)
            self.assertIn("unittest", self.manager.astroid_cache)

    def test_do_not_expose_main(self) -> None:
        obj = self.manager.ast_from_module_name("__main__")
        self.assertEqual(obj.name, "__main__")
        self.assertEqual(obj.items(), [])

    def test_ast_from_module_name(self) -> None:
        ast = self.manager.ast_from_module_name("unittest")
        self.assertEqual(ast.name, "unittest")
        self.assertIn("unittest", self.manager.astroid_cache)

    def test_ast_from_module_name_not_python_source(self) -> None:
        ast = self.manager.ast_from_module_name("time")
        self.assertEqual(ast.name, "time")
        self.assertIn("time", self.manager.astroid_cache)
        self.assertEqual(ast.pure_python, False)

    def test_ast_from_module_name_astro_builder_exception(self) -> None:
        self.assertRaises(
            AstroidBuildingError,
            self.manager.ast_from_module_name,
            "unhandledModule",
        )

    def test_ast_from_module_name_extension_shadowing_stdlib(self) -> None:
        """An extension outside the stdlib is stubbed, not imported."""
        modname = "colorsys"
        with tempfile.TemporaryDirectory() as tmpdir:
            extension = modname + importlib.machinery.EXTENSION_SUFFIXES[0]
            with open(os.path.join(tmpdir, extension), "wb"):
                pass
            sys.path.insert(0, tmpdir)
            try:
                ast = self.manager.ast_from_module_name(modname)
            finally:
                sys.path.remove(tmpdir)
        self.assertEqual(ast.name, modname)
        self.assertEqual(ast.items(), [])

    def test_extension_without_source_remains_empty_when_stubs_preferred(self) -> None:
        modname = "compiled_mod_without_source"
        with tempfile.TemporaryDirectory() as tmpdir:
            extension = modname + importlib.machinery.EXTENSION_SUFFIXES[0]
            with open(os.path.join(tmpdir, extension), "wb"):
                pass
            with (
                resources.augmented_sys_path([tmpdir]),
                mock.patch.dict(manager.AstroidManager.brain, prefer_stubs=True),
            ):
                module = self.manager.ast_from_module_name(modname)
        self.assertEqual(module.name, modname)
        self.assertEqual(module.items(), [])

    def test_extension_uses_python_source_when_stubs_preferred(self) -> None:
        modname = "compiled_mod_with_source"
        with tempfile.TemporaryDirectory() as tmpdir:
            extension = modname + importlib.machinery.EXTENSION_SUFFIXES[0]
            with open(os.path.join(tmpdir, extension), "wb"):
                pass
            with open(
                os.path.join(tmpdir, f"{modname}.py"), "w", encoding="utf-8"
            ) as source:
                source.write("value = 1\n")
            with (
                resources.augmented_sys_path([tmpdir]),
                mock.patch.dict(manager.AstroidManager.brain, prefer_stubs=True),
            ):
                module = self.manager.ast_from_module_name(modname)
        self.assertFalse(module.is_stub)
        self.assertIn("value", module.locals)

    def test_standalone_pyi_is_discovered(self) -> None:
        modname = "stub_only_mod"
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(
                os.path.join(tmpdir, f"{modname}.pyi"), "w", encoding="utf-8"
            ) as stub:
                stub.write("value: int\n")
            with resources.augmented_sys_path([tmpdir]):
                module = self.manager.ast_from_module_name(modname)
        self.assertTrue(module.is_stub)
        self.assertIn("value", module.locals)

    def test_python_source_is_preferred_over_pyi_by_default(self) -> None:
        modname = "module_with_source_and_stub"
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(
                os.path.join(tmpdir, f"{modname}.py"), "w", encoding="utf-8"
            ) as source:
                source.write("source = True\n")
            with open(
                os.path.join(tmpdir, f"{modname}.pyi"), "w", encoding="utf-8"
            ) as stub:
                stub.write("stub: bool\n")
            with resources.augmented_sys_path([tmpdir]):
                module = self.manager.ast_from_module_name(modname)
        self.assertFalse(module.is_stub)
        self.assertIn("source", module.locals)
        self.assertNotIn("stub", module.locals)

    def test_pyi_is_preferred_over_python_source_when_stubs_preferred(self) -> None:
        modname = "preferred_stub"
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(
                os.path.join(tmpdir, f"{modname}.py"), "w", encoding="utf-8"
            ) as source:
                source.write("source = True\n")
            with open(
                os.path.join(tmpdir, f"{modname}.pyi"), "w", encoding="utf-8"
            ) as stub:
                stub.write("stub: bool\n")
            with (
                resources.augmented_sys_path([tmpdir]),
                mock.patch.dict(manager.AstroidManager.brain, prefer_stubs=True),
            ):
                module = self.manager.ast_from_module_name(modname)
        self.assertTrue(module.is_stub)
        self.assertIn("stub", module.locals)
        self.assertNotIn("source", module.locals)

    def test_extension_uses_pyi_when_stubs_preferred(self) -> None:
        modname = "compiled_mod_with_stub"
        with tempfile.TemporaryDirectory() as tmpdir:
            extension = modname + importlib.machinery.EXTENSION_SUFFIXES[0]
            with open(os.path.join(tmpdir, extension), "wb"):
                pass
            with open(
                os.path.join(tmpdir, f"{modname}.pyi"), "w", encoding="utf-8"
            ) as stub:
                stub.write("value: int\n")
            with (
                resources.augmented_sys_path([tmpdir]),
                mock.patch.dict(manager.AstroidManager.brain, prefer_stubs=True),
            ):
                module = self.manager.ast_from_module_name(modname)
        self.assertTrue(module.is_stub)
        self.assertIn("value", module.locals)

    def test_extension_does_not_use_pyi_by_default(self) -> None:
        modname = "compiled_mod_with_ignored_stub"
        with tempfile.TemporaryDirectory() as tmpdir:
            extension = modname + importlib.machinery.EXTENSION_SUFFIXES[0]
            with open(os.path.join(tmpdir, extension), "wb"):
                pass
            with open(
                os.path.join(tmpdir, f"{modname}.pyi"), "w", encoding="utf-8"
            ) as stub:
                stub.write("value: int\n")
            with resources.augmented_sys_path([tmpdir]):
                module = self.manager.ast_from_module_name(modname)
        self.assertFalse(module.is_stub)
        self.assertNotIn("value", module.locals)

    def test_c_module_load_error_is_wrapped(self) -> None:
        module_spec = spec.ModuleSpec("broken_builtin", spec.ModuleType.C_BUILTIN)
        with mock.patch.object(
            manager, "load_module_from_name", side_effect=RuntimeError("broken")
        ):
            with self.assertRaisesRegex(AstroidImportError, "Loading broken_builtin"):
                self.manager._ast_from_c_module("broken_builtin", module_spec)

    def test_can_load_extension_stdlib_name_without_location(self) -> None:
        """A stdlib name with no resolved location is not trusted."""
        self.assertFalse(self.manager._can_load_extension("colorsys", None))

    def _test_ast_from_old_namespace_package_protocol(self, root: str) -> None:
        origpath = sys.path[:]
        paths = [resources.find(f"data/path_{root}_{index}") for index in range(1, 4)]
        sys.path.extend(paths)
        try:
            for name in ("foo", "bar", "baz"):
                module = self.manager.ast_from_module_name("package." + name)
                self.assertIsInstance(module, nodes.Module)
        finally:
            sys.path = origpath

    def test_ast_from_namespace_pkgutil(self) -> None:
        self._test_ast_from_old_namespace_package_protocol("pkgutil")

    def test_ast_from_namespace_pkg_resources(self) -> None:
        self._test_ast_from_old_namespace_package_protocol("pkg_resources")

    def test_identify_old_namespace_package_protocol(self) -> None:
        # Like the above cases, this package follows the old namespace package protocol
        # astroid currently assumes such packages are in sys.modules, so import it
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                category=UserWarning,
                message=".*pkg_resources is deprecated.*",
            )

            # pylint: disable-next=import-outside-toplevel
            import tests.testdata.python3.data.path_pkg_resources_1.package.foo as _  # noqa

        self.assertTrue(
            util.is_namespace("tests.testdata.python3.data.path_pkg_resources_1")
        )

    def test_submodule_homonym_with_non_module(self) -> None:
        self.assertFalse(
            util.is_namespace("tests.testdata.python3.data.parent_of_homonym.doc")
        )

    def test_module_is_not_namespace(self) -> None:
        self.assertFalse(util.is_namespace("tests.testdata.python3.data.all"))
        self.assertFalse(util.is_namespace("__main__"))
        self.assertFalse(
            util.is_namespace(next(iter(EXT_LIB_DIRS)).rsplit("/", maxsplit=1)[-1]),
        )
        self.assertFalse(util.is_namespace("importlib._bootstrap"))

    def test_module_unexpectedly_missing_spec(self) -> None:
        astroid_module = sys.modules["astroid"]
        original_spec = astroid_module.__spec__
        del astroid_module.__spec__
        try:
            self.assertFalse(util.is_namespace("astroid"))
        finally:
            astroid_module.__spec__ = original_spec

    @mock.patch(
        "astroid.interpreter._import.util._find_spec_from_path",
        side_effect=AttributeError,
    )
    def test_module_unexpectedly_missing_path(self, mocked) -> None:
        """Https://github.com/pylint-dev/pylint/issues/7592."""
        self.assertFalse(util.is_namespace("astroid"))

    def test_module_unexpectedly_spec_is_none(self) -> None:
        astroid_module = sys.modules["astroid"]
        original_spec = astroid_module.__spec__
        astroid_module.__spec__ = None
        try:
            self.assertFalse(util.is_namespace("astroid"))
        finally:
            astroid_module.__spec__ = original_spec

    def test_implicit_namespace_package(self) -> None:
        data_dir = os.path.dirname(resources.find("data/namespace_pep_420"))
        contribute = os.path.join(data_dir, "contribute_to_namespace")
        for value in (data_dir, contribute):
            sys.path.insert(0, value)

        try:
            module = self.manager.ast_from_module_name("namespace_pep_420.module")
            self.assertIsInstance(module, nodes.Module)
            self.assertEqual(module.name, "namespace_pep_420.module")
            var = next(module.igetattr("var"))
            self.assertIsInstance(var, nodes.Const)
            self.assertEqual(var.value, 42)
        finally:
            for _ in range(2):
                sys.path.pop(0)

    @pytest.mark.skipif(
        IS_PYPY,
        reason="PyPy provides no way to tell apart frozen stdlib from old-style namespace packages",
    )
    def test_namespace_package_pth_support(self) -> None:
        pth = "foogle_fax-0.12.5-py2.7-nspkg.pth"
        _load_namespace_package_pth(pth)

        try:
            module = self.manager.ast_from_module_name("foogle.fax")
            submodule = next(module.igetattr("a"))
            value = next(submodule.igetattr("x"))
            self.assertIsInstance(value, nodes.Const)
            with self.assertRaises(AstroidImportError):
                self.manager.ast_from_module_name("foogle.moogle")
        finally:
            sys.modules.pop("foogle", None)
            sys.modules.pop("foogle.crank", None)

    @pytest.mark.skipif(
        IS_PYPY,
        reason="PyPy provides no way to tell apart frozen stdlib from old-style namespace packages",
    )
    def test_nested_namespace_import(self) -> None:
        pth = "foogle_fax-0.12.5-py2.7-nspkg.pth"
        _load_namespace_package_pth(pth)
        try:
            self.manager.ast_from_module_name("foogle.crank")
        finally:
            sys.modules.pop("foogle", None)
            sys.modules.pop("foogle.crank", None)

    def test_namespace_and_file_mismatch(self) -> None:
        filepath = unittest.__file__
        ast = self.manager.ast_from_file(filepath)
        self.assertEqual(ast.name, "unittest")
        pth = "foogle_fax-0.12.5-py2.7-nspkg.pth"
        _load_namespace_package_pth(pth)
        try:
            with self.assertRaises(AstroidImportError):
                self.manager.ast_from_module_name("unittest.foogle.fax")
        finally:
            sys.modules.pop("foogle", None)
            sys.modules.pop("foogle.crank", None)

    def _test_ast_from_zip(self, archive: str) -> None:
        sys.modules.pop("mypypa", None)
        archive_path = resources.find(archive)
        sys.path.insert(0, archive_path)
        module = self.manager.ast_from_module_name("mypypa")
        self.assertEqual(module.name, "mypypa")
        end = os.path.join(archive, "mypypa")
        self.assertTrue(
            module.file.endswith(end), f"{module.file} doesn't endswith {end}"
        )

    @contextmanager
    def _restore_package_cache(self) -> Iterator:
        orig_path = sys.path[:]
        orig_pathcache = sys.path_importer_cache.copy()
        orig_modcache = self.manager.astroid_cache.copy()
        orig_modfilecache = self.manager._mod_file_cache.copy()
        orig_importhooks = self.manager._failed_import_hooks[:]
        yield
        self.manager._failed_import_hooks = orig_importhooks
        self.manager._mod_file_cache = orig_modfilecache
        self.manager.astroid_cache = orig_modcache
        sys.path_importer_cache = orig_pathcache
        sys.path = orig_path

    def test_ast_from_module_name_egg(self) -> None:
        with self._restore_package_cache():
            self._test_ast_from_zip(
                os.path.sep.join(["data", os.path.normcase("MyPyPa-0.1.0-py2.5.egg")])
            )

    def test_ast_from_module_name_zip(self) -> None:
        with self._restore_package_cache():
            self._test_ast_from_zip(
                os.path.sep.join(["data", os.path.normcase("MyPyPa-0.1.0-py2.5.zip")])
            )

    def test_ast_from_module_name_pyz(self) -> None:
        try:
            linked_file_name = os.path.join(
                resources.RESOURCE_PATH, "MyPyPa-0.1.0-py2.5.pyz"
            )
            os.symlink(
                os.path.join(resources.RESOURCE_PATH, "MyPyPa-0.1.0-py2.5.zip"),
                linked_file_name,
            )

            with self._restore_package_cache():
                self._test_ast_from_zip(linked_file_name)
        finally:
            os.remove(linked_file_name)

    def test_ast_from_module_name_pyz_with_submodule(self) -> None:
        with self._restore_package_cache():
            archive_path = os.path.join(resources.RESOURCE_PATH, "x.zip")
            sys.path.insert(0, archive_path)
            module = self.manager.ast_from_module_name("xxx.test")
            self.assertEqual(module.name, "xxx.test")
            end = os.path.join(archive_path, "xxx", "test")
            self.assertTrue(
                module.file.endswith(end), f"{module.file} doesn't endswith {end}"
            )

    def test_ast_from_module_name_builtin_name_in_zip_package(self) -> None:
        """A builtin name under a package from a zip does not import the package."""
        with self._restore_package_cache():
            sys.modules.pop("mypypa", None)
            sys.path.insert(0, resources.find("data/MyPyPa-0.1.0-py2.5.zip"))
            try:
                with self.assertRaises(AstroidImportError):
                    self.manager.ast_from_module_name("mypypa.sys")
                self.assertNotIn("mypypa", sys.modules)
            finally:
                sys.modules.pop("mypypa", None)

    def test_ast_from_module_name_stdlib_name_in_zip_package(self) -> None:
        """A stdlib name under a package from a zip is not the stdlib module."""
        with self._restore_package_cache():
            sys.path.insert(0, resources.find("data/MyPyPa-0.1.0-py2.5.zip"))
            for name in ("mypypa.json", "mypypa.os"):
                with self.subTest(name=name), self.assertRaises(AstroidImportError):
                    self.manager.ast_from_module_name(name)

    def test_find_spec_submodule_not_searched_in_given_path(self) -> None:
        """A submodule is not searched in the path given for its parent."""
        zip_path = resources.find("data/MyPyPa-0.1.0-py2.5.zip")
        data_path = resources.find("data")
        with self._restore_package_cache():
            # "module" is data/module.py: a top-level module of the given path.
            self.assertEqual(
                spec.find_spec(["module"], [zip_path, data_path]).type,
                spec.ModuleType.PY_SOURCE,
            )
            with self.assertRaises(ImportError):
                spec.find_spec(["mypypa", "module"], [zip_path, data_path])

    def test_zip_import_data(self) -> None:
        """Check if zip_import_data works."""
        with self._restore_package_cache():
            filepath = resources.find("data/MyPyPa-0.1.0-py2.5.zip/mypypa")
            ast = self.manager.zip_import_data(filepath)
            self.assertEqual(ast.name, "mypypa")

    def test_zip_import_data_without_zipimport(self) -> None:
        """Check if zip_import_data return None without zipimport."""
        self.assertEqual(self.manager.zip_import_data("path"), None)

    def test_file_from_module(self) -> None:
        """Check if the unittest filepath is equals to the result of the method."""
        module_spec = self.manager.file_from_module_name("unittest", None)
        self.assertEqual(
            _get_file_from_object(unittest),
            module_spec.location,
        )
        self.assertIs(self.manager.file_from_module_name("unittest", None), module_spec)

    def test_file_from_module_name_astro_building_exception(self) -> None:
        """Check if the method raises an exception with a wrong module name."""
        self.assertRaises(
            AstroidBuildingError,
            self.manager.file_from_module_name,
            "unhandledModule",
            None,
        )

    def test_ast_from_module(self) -> None:
        ast = self.manager.ast_from_module(unittest)
        self.assertEqual(ast.pure_python, True)
        ast = self.manager.ast_from_module(time)
        self.assertEqual(ast.pure_python, False)

    def test_ast_from_module_cache(self) -> None:
        """Check if the module is in the cache manager."""
        ast = self.manager.ast_from_module(unittest)
        self.assertEqual(ast.name, "unittest")
        self.assertIn("unittest", self.manager.astroid_cache)

    def test_ast_from_class(self) -> None:
        ast = self.manager.ast_from_class(int)
        self.assertEqual(ast.name, "int")
        self.assertEqual(ast.parent.frame().name, "builtins")
        self.assertEqual(ast.parent.frame().name, "builtins")

        ast = self.manager.ast_from_class(object)
        self.assertEqual(ast.name, "object")
        self.assertEqual(ast.parent.frame().name, "builtins")
        self.assertEqual(ast.parent.frame().name, "builtins")
        self.assertIn("__setattr__", ast)

    def test_ast_from_class_with_module(self) -> None:
        """Check if the method works with the module name."""
        ast = self.manager.ast_from_class(int, int.__module__)
        self.assertEqual(ast.name, "int")
        self.assertEqual(ast.parent.frame().name, "builtins")
        self.assertEqual(ast.parent.frame().name, "builtins")

        ast = self.manager.ast_from_class(object, object.__module__)
        self.assertEqual(ast.name, "object")
        self.assertEqual(ast.parent.frame().name, "builtins")
        self.assertEqual(ast.parent.frame().name, "builtins")
        self.assertIn("__setattr__", ast)

    def test_ast_from_class_attr_error(self) -> None:
        """Give a wrong class at the ast_from_class method."""
        self.assertRaises(AstroidBuildingError, self.manager.ast_from_class, None)

    def test_failed_import_hooks(self) -> None:
        def hook(modname: str):
            if modname == "foo.bar":
                return unittest

            raise AstroidBuildingError()

        with self.assertRaises(AstroidBuildingError):
            self.manager.ast_from_module_name("foo.bar")

        with self._restore_package_cache():
            self.manager.register_failed_import_hook(hook)
            self.assertEqual(unittest, self.manager.ast_from_module_name("foo.bar"))
            with self.assertRaises(AstroidBuildingError):
                self.manager.ast_from_module_name("foo.bar.baz")

    def test_same_name_import_module(self) -> None:
        """Test inference of an import statement with the same name as the module.

        See https://github.com/pylint-dev/pylint/issues/5151.
        """
        math_file = resources.find("data/import_conflicting_names/math.py")
        module = self.manager.ast_from_file(math_file)

        # Change the cache key and module name to mimic importing the test file
        # from the root/top level. This creates a clash between math.py and stdlib math.
        self.manager.astroid_cache["math"] = self.manager.astroid_cache.pop(module.name)
        module.name = "math"

        # Infer the 'import math' statement
        stdlib_math = next(module.body[1].value.args[0].infer())
        assert self.manager.astroid_cache["math"] != stdlib_math

    def test_raises_exception_for_empty_modname(self) -> None:
        with pytest.raises(AstroidBuildingError):
            self.manager.ast_from_module_name(None)

    def test_denied_modules_raise(self) -> None:
        self.manager.module_denylist.add("random")
        with pytest.raises(AstroidImportError, match="random"):
            self.manager.ast_from_module_name("random")
        # and module not in the deny list shouldn't raise
        self.manager.ast_from_module_name("math")


class PreferStubsCacheTest(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = test_utils.brainless_manager()
        self.addCleanup(astroid.MANAGER.clear_cache)
        self.addCleanup(setattr, self.manager, "prefer_stubs", False)

    def test_unchanged_value_keeps_inference_results(self) -> None:
        node = astroid.extract_node("""
        import collections
        collections.namedtuple("A", "x")
        """)
        inferred = next(node.infer())
        self.manager.prefer_stubs = False
        self.assertIs(next(node.infer()), inferred)

    def test_module_follows_prefer_stubs(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            modname = "module_with_stub"
            path = os.path.join(tmpdir, f"{modname}.py")
            Path(path).touch()
            Path(tmpdir, f"{modname}.pyi").touch()
            self.assertFalse(self.manager.ast_from_file(path).is_stub)
            self.manager.prefer_stubs = True
            self.assertTrue(self.manager.ast_from_file(path).is_stub)
            self.assertTrue(self.manager.ast_from_module_name(modname).is_stub)
            self.manager.prefer_stubs = False
            self.assertFalse(self.manager.ast_from_module_name(modname).is_stub)

    def test_modules_not_found_again_by_name_are_kept(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            Path(tmpdir, "found_elsewhere.py").touch()
            path = os.path.join(tmpdir, "renamed.py")
            Path(path).touch()
            Path(tmpdir, "renamed.pyi").touch()
            modules = [
                self.manager.ast_from_file(path, modname)
                for modname in ("not_found", "found_elsewhere", "sys")
            ]
            self.manager.prefer_stubs = True
            for module in modules:
                self.assertIs(self.manager.ast_from_module_name(module.name), module)

    def test_modules_without_another_source_are_kept(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            Path(tmpdir, "without_stub.py").touch()
            removed = os.path.join(tmpdir, "removed.py")
            Path(removed).touch()
            modules = [
                self.manager.ast_from_module_name("without_stub"),
                self.manager.ast_from_module_name("removed"),
            ]
            os.remove(removed)
            with self.assertRaises(AstroidImportError):
                self.manager.ast_from_module_name("missing")
            for prefer_stubs in (True, False):
                self.manager.prefer_stubs = prefer_stubs
                for module in modules:
                    self.assertIs(self.manager.astroid_cache[module.name], module)

    def test_module_built_from_string_is_kept(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            modname = "string_with_stub"
            path = os.path.join(tmpdir, f"{modname}.py")
            Path(path).touch()
            Path(tmpdir, f"{modname}.pyi").touch()
            module = self.manager.ast_from_string("value = 1", modname, path)
            self.manager.prefer_stubs = True
            self.assertIs(self.manager.ast_from_module_name(modname), module)

    def test_extension_follows_prefer_stubs(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            modname = "extension_with_stub"
            Path(tmpdir, modname + importlib.machinery.EXTENSION_SUFFIXES[0]).touch()
            Path(tmpdir, f"{modname}.pyi").write_text("value: int\n", encoding="utf-8")
            self.assertNotIn("value", self.manager.ast_from_module_name(modname))
            self.manager.prefer_stubs = True
            self.assertIn("value", self.manager.ast_from_module_name(modname))
            self.manager.prefer_stubs = False
            self.assertNotIn("value", self.manager.ast_from_module_name(modname))

    def test_extension_not_cached_between_changes_follows_prefer_stubs(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            modname = "extension_with_stub"
            Path(tmpdir, modname + importlib.machinery.EXTENSION_SUFFIXES[0]).touch()
            Path(tmpdir, f"{modname}.pyi").write_text("value: int\n", encoding="utf-8")
            self.manager.ast_from_module_name(modname)
            for prefer_stubs in (True, False, True):
                self.manager.prefer_stubs = prefer_stubs
            self.assertIn("value", self.manager.ast_from_module_name(modname))

    def test_extensions_not_built_from_a_stub_are_kept(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            suffix = importlib.machinery.EXTENSION_SUFFIXES[0]
            Path(tmpdir, f"extension_without_stub{suffix}").touch()
            Path(tmpdir, f"loaded_later{suffix}").touch()
            Path(tmpdir, "loaded_later.pyi").touch()
            loaded = types.ModuleType("loaded_extension")
            extension = os.path.join(tmpdir, f"loaded_extension{suffix}")
            Path(extension).touch()
            loaded.__file__ = extension
            Path(tmpdir, "loaded_extension.pyi").touch()
            self.manager.extension_package_whitelist.add("loaded_extension")
            with mock.patch.object(
                manager, "load_module_from_name", return_value=loaded
            ):
                modules = [
                    self.manager.ast_from_module_name("extension_without_stub"),
                    self.manager.ast_from_module_name("loaded_later"),
                    self.manager.ast_from_module_name("loaded_extension"),
                ]
            self.manager.extension_package_whitelist.add("loaded_later")
            self.manager.prefer_stubs = True
            for module in modules:
                self.assertIs(self.manager.astroid_cache[module.name], module)

    def test_other_modules_named_like_an_extension_are_kept(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            suffix = importlib.machinery.EXTENSION_SUFFIXES[0]
            Path(tmpdir, f"from_string{suffix}").touch()
            Path(tmpdir, f"from_file{suffix}").touch()
            Path(tmpdir, "from_file.pyi").touch()
            stub = os.path.join(tmpdir, "from_string.pyi")
            Path(stub).touch()
            path = os.path.join(tmpdir, "other_file.py")
            Path(path).touch()
            modules = [
                self.manager.ast_from_string("value = 1", "from_string", stub),
                self.manager.ast_from_file(path, "from_file"),
            ]
            for module in modules:
                self.manager.ast_from_module_name(module.name, use_cache=False)
            for prefer_stubs in (True, False):
                self.manager.prefer_stubs = prefer_stubs
                for module in modules:
                    self.assertIs(self.manager.astroid_cache[module.name], module)

    def test_dependent_inference_follows_prefer_stubs(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            Path(tmpdir, "inferred_dependency.py").write_text(
                "value = 1\n", encoding="utf-8"
            )
            Path(tmpdir, "inferred_dependency.pyi").write_text(
                'value = "stub"\n', encoding="utf-8"
            )
            node = astroid.extract_node("""
            import inferred_dependency
            inferred_dependency.value + inferred_dependency.value
            """)
            self.assertEqual(next(node.infer()).value, 2)
            astroid.MANAGER.prefer_stubs = True
            self.assertEqual(next(node.infer()).value, "stubstub")

    def test_inference_tip_result_follows_prefer_stubs(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            Path(tmpdir, "tip_dependency.py").write_text(
                'field = "from_source"\n', encoding="utf-8"
            )
            Path(tmpdir, "tip_dependency.pyi").write_text(
                'field = "from_stub"\n', encoding="utf-8"
            )
            node = astroid.extract_node("""
            import collections
            import tip_dependency
            collections.namedtuple("A", tip_dependency.field)
            """)
            self.assertIn("from_source", next(node.infer()).instance_attrs)
            astroid.MANAGER.prefer_stubs = True
            self.assertIn("from_stub", next(node.infer()).instance_attrs)

    def test_metaclass_attribute_follows_prefer_stubs(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            Path(tmpdir, "metaclass_module.py").write_text(
                "class Meta(type):\n    color = 1\n", encoding="utf-8"
            )
            Path(tmpdir, "metaclass_module.pyi").write_text(
                "class Meta(type):\n    color = 2\n", encoding="utf-8"
            )
            dog = astroid.extract_node("""
            import metaclass_module
            class Dog(metaclass=metaclass_module.Meta): ...
            """)
            (color,) = dog.getattr("color", class_context=True)
            self.assertEqual(color.parent.value.value, 1)
            astroid.MANAGER.prefer_stubs = True
            (color,) = dog.getattr("color", class_context=True)
            self.assertEqual(color.parent.value.value, 2)

    def test_manager_with_its_own_cache_updates_the_shared_cache(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            resources.augmented_sys_path([tmpdir]),
        ):
            modname = "shared_with_stub"
            Path(tmpdir, f"{modname}.py").touch()
            Path(tmpdir, f"{modname}.pyi").touch()
            self.assertFalse(astroid.MANAGER.ast_from_module_name(modname).is_stub)
            self.manager.prefer_stubs = True
            self.assertTrue(astroid.MANAGER.ast_from_module_name(modname).is_stub)


class IsolatedAstroidManagerTest(unittest.TestCase):
    @pytest.mark.skipif(PY312_PLUS, reason="distutils was removed in python 3.12")
    def test_no_user_warning(self):
        """When Python 3.12 is minimum, this test will no longer provide value."""
        mgr = manager.AstroidManager()
        self.addCleanup(mgr.clear_cache)
        with warnings.catch_warnings():
            warnings.filterwarnings("error", category=UserWarning)
            mgr.ast_from_module_name("setuptools")
            try:
                mgr.ast_from_module_name("pip")
            except astroid.AstroidImportError:
                pytest.skip("pip is not installed")


class BorgAstroidManagerTC(unittest.TestCase):
    def test_borg(self) -> None:
        """Test that the AstroidManager is really a borg, i.e. that two different
        instances has same cache.
        """
        first_manager = manager.AstroidManager()
        built = first_manager.ast_from_module_name("builtins")

        second_manager = manager.AstroidManager()
        second_built = second_manager.ast_from_module_name("builtins")
        self.assertIs(built, second_built)

    def test_max_inferable_values(self) -> None:
        mgr = manager.AstroidManager()
        original_limit = mgr.max_inferable_values

        def reset_limit():
            nonlocal original_limit
            manager.AstroidManager().max_inferable_values = original_limit

        self.addCleanup(reset_limit)

        mgr.max_inferable_values = 4
        self.assertEqual(manager.AstroidManager.brain["max_inferable_values"], 4)


class ClearCacheTest(unittest.TestCase):
    def test_clear_cache_clears_other_lru_caches(self) -> None:
        lrus = (
            astroid.nodes._base_nodes.LookupMixIn.lookup,
            astroid.modutils._cache_normalize_path_,
            util.is_namespace,
            astroid.interpreter.objectmodel.ObjectModel.attributes,
            ClassDef._metaclass_lookup_attribute,
        )

        # Get a baseline for the size of the cache after simply calling bootstrap()
        baseline_cache_infos = [lru.cache_info() for lru in lrus]

        # Generate some hits and misses
        module = Module("", file="", path=[], package=False)
        ClassDef(
            "",
            lineno=0,
            col_offset=0,
            end_lineno=0,
            end_col_offset=0,
            parent=module,
        ).lookup("garbage")
        module_in_path("unittest", "garbage_path")
        util.is_namespace("unittest")
        astroid.interpreter.objectmodel.ObjectModel().attributes()
        with pytest.raises(AttributeInferenceError):
            ClassDef(
                "",
                lineno=0,
                col_offset=0,
                end_lineno=0,
                end_col_offset=0,
                parent=module,
            ).getattr("garbage")

        # Did the hits or misses actually happen?
        incremented_cache_infos = [lru.cache_info() for lru in lrus]
        for incremented_cache, baseline_cache in zip(
            incremented_cache_infos, baseline_cache_infos
        ):
            with self.subTest(incremented_cache=incremented_cache):
                self.assertGreater(
                    incremented_cache.hits + incremented_cache.misses,
                    baseline_cache.hits + baseline_cache.misses,
                )

        astroid.MANAGER.clear_cache()  # also calls bootstrap()

        self.assertEqual(astroid.context._INFERENCE_CACHE, {})

        # The cache sizes are now as low or lower than the original baseline
        cleared_cache_infos = [lru.cache_info() for lru in lrus]
        for cleared_cache, baseline_cache in zip(
            cleared_cache_infos, baseline_cache_infos
        ):
            with self.subTest(cleared_cache=cleared_cache):
                # less equal because the "baseline" might have had multiple calls to bootstrap()
                self.assertLessEqual(cleared_cache.currsize, baseline_cache.currsize)

    def test_file_cache_after_clear_cache(self) -> None:
        """Test to mimic the behavior of how pylint lints file and
        ensure clear cache clears everything stored in the cache.
        See https://github.com/pylint-dev/pylint/pull/9932#issuecomment-2364985551
        for more information.
        """
        orig_sys_path = sys.path[:]
        try:
            search_path = resources.RESOURCE_PATH
            sys.path.insert(0, search_path)
            node = astroid.MANAGER.ast_from_file(resources.find("data/cache/a.py"))
            self.assertEqual(node.name, "cache.a")

            # This import from statement should succeed and update the astroid cache
            importfrom_node = astroid.extract_node("from cache import a")
            importfrom_node.do_import_module(importfrom_node.modname)
        finally:
            sys.path = orig_sys_path

        astroid.MANAGER.clear_cache()

        importfrom_node = astroid.extract_node("from cache import a")
        # Try import from again after clear cache, this should raise an error
        with self.assertRaises(AstroidBuildingError):
            importfrom_node.do_import_module(importfrom_node.modname)

    def test_brain_plugins_reloaded_after_clearing_cache(self) -> None:
        astroid.MANAGER.clear_cache()
        format_call = astroid.extract_node("''.format()")
        inferred = next(format_call.infer())
        self.assertIsInstance(inferred, Const)

    def test_builtins_inference_after_clearing_cache(self) -> None:
        astroid.MANAGER.clear_cache()
        isinstance_call = astroid.extract_node("isinstance(1, int)")
        inferred = next(isinstance_call.infer())
        self.assertIs(inferred.value, True)

    def test_builtins_inference_after_clearing_cache_manually(self) -> None:
        # Not recommended to manipulate this, so we detect it and call clear_cache() instead
        astroid.MANAGER.brain["astroid_cache"].clear()
        isinstance_call = astroid.extract_node("isinstance(1, int)")
        inferred = next(isinstance_call.infer())
        self.assertIs(inferred.value, True)


class FileParseFailureTest(unittest.TestCase):
    @unittest.mock.patch(
        "astroid.manager.AstroidBuilder.file_build", side_effect=RecursionError
    )
    def test_recursion_error(self, _mock) -> None:
        filepath = unittest.__file__
        with self.assertRaises(RecursionError) as cm:
            astroid.MANAGER.ast_from_file(filepath)
        self.assertIn("sys.setrecursionlimit", cm.exception.__notes__[0])


class NamespacePthParserTest(unittest.TestCase):
    """Direct coverage for the .pth parsing helpers used by namespace tests."""

    def test_parse_extracts_quoted_tuple(self) -> None:
        line = "import sys; p = os.path.join(s, *('foogle', 'crank'))"
        self.assertEqual(_parse_pth_package_parts(line), ("foogle", "crank"))

    def test_parse_handles_double_quotes_and_whitespace(self) -> None:
        line = '*(  "foo" ,  "bar" )'
        self.assertEqual(_parse_pth_package_parts(line), ("foo", "bar"))

    def test_parse_skips_empty_tokens(self) -> None:
        line = "*('foo', '', 'bar',)"
        self.assertEqual(_parse_pth_package_parts(line), ("foo", "bar"))

    def test_parse_returns_empty_when_no_match(self) -> None:
        self.assertEqual(_parse_pth_package_parts("# comment only"), ())
        self.assertEqual(_parse_pth_package_parts(""), ())


@pytest.fixture(name="fruit_package")
def fixture_fruit_package(tmp_path, monkeypatch) -> Iterator[str]:
    """A package that imports itself, in a directory of ``sys.path``.

    Yield the path of its ``__init__.py`` through a symbolic link.
    """
    real = tmp_path / "real" / "fruit"
    real.mkdir(parents=True)
    (real / "__init__.py").write_text("from fruit import apple\n", encoding="utf-8")
    (real / "apple.py").write_text('color = "red"\n', encoding="utf-8")
    link = tmp_path / "link"
    link.mkdir()
    (link / "fruit").symlink_to(real, target_is_directory=True)
    monkeypatch.syspath_prepend(str(real.parent))
    yield str(link / "fruit" / "__init__.py")
    astroid.MANAGER.astroid_cache.pop("fruit", None)
    astroid.MANAGER.astroid_cache.pop("fruit.apple", None)


@pytest.mark.skipif(sys.platform == "win32", reason="Symbolic links need privileges")
def test_package_importing_itself_through_a_symlink(fruit_package: str) -> None:
    """A package reached through a symbolic link is built only once.

    The import system finds the real file, which is the one already built.
    Building it again for each ``from fruit import apple`` never ends.
    """
    package = astroid.MANAGER.ast_from_file(fruit_package, "fruit")
    assert astroid.MANAGER.ast_from_module_name("fruit", use_cache=False) is package
    (apple,) = package.igetattr("apple")
    assert isinstance(apple, Module)
    assert apple.name == "fruit.apple"


@pytest.mark.skipif(sys.platform == "win32", reason="Symbolic links need privileges")
def test_ast_from_file_replaces_a_cached_module_without_file(
    fruit_package: str,
) -> None:
    """A cached module that has no file is not the file that is asked for."""
    without_file = Module("fruit")
    assert without_file.file is None
    astroid.MANAGER.astroid_cache["fruit"] = without_file
    package = astroid.MANAGER.ast_from_file(fruit_package, "fruit")
    assert package is not without_file
    assert package.file == fruit_package
