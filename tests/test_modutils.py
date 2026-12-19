# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Unit tests for module modutils (module manipulation utilities)."""

import contextlib
import email
import importlib.machinery
import logging
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock
import xml
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree

import pytest
from pytest import CaptureFixture, LogCaptureFixture

import astroid
from astroid import modutils
from astroid.interpreter._import import spec, util

from . import resources

try:
    import urllib3  # type: ignore[import]

    HAS_URLLIB3_V1 = urllib3.__version__.startswith("1")
except ImportError:
    HAS_URLLIB3_V1 = False


def _get_file_from_object(obj) -> str:
    return modutils._path_from_filename(obj.__file__)


class ModuleFileTest(unittest.TestCase):
    package = "mypypa"

    def tearDown(self) -> None:
        astroid.MANAGER.clear_cache()
        for k in list(sys.path_importer_cache):
            if "MyPyPa" in k:
                del sys.path_importer_cache[k]

    def test_find_zipped_module(self) -> None:
        found_spec = spec.find_spec(
            [self.package], [resources.find("data/MyPyPa-0.1.0-py2.5.zip")]
        )
        self.assertEqual(found_spec.type, spec.ModuleType.PY_ZIPMODULE)
        self.assertEqual(
            found_spec.location.split(os.sep)[-3:],
            ["data", "MyPyPa-0.1.0-py2.5.zip", self.package],
        )

    def test_find_egg_module(self) -> None:
        found_spec = spec.find_spec(
            [self.package], [resources.find("data/MyPyPa-0.1.0-py2.5.egg")]
        )
        self.assertEqual(found_spec.type, spec.ModuleType.PY_ZIPMODULE)
        self.assertEqual(
            found_spec.location.split(os.sep)[-3:],
            ["data", "MyPyPa-0.1.0-py2.5.egg", self.package],
        )


class LoadModuleFromNameTest(unittest.TestCase):
    """Load a python module from its name."""

    def test_known_values_load_module_from_name_1(self) -> None:
        self.assertEqual(modutils.load_module_from_name("sys"), sys)

    def test_known_values_load_module_from_name_2(self) -> None:
        self.assertEqual(modutils.load_module_from_name("os.path"), os.path)

    def test_raise_load_module_from_name_1(self) -> None:
        self.assertRaises(
            ImportError, modutils.load_module_from_name, "_this_module_does_not_exist_"
        )


def test_import_dotted_library(
    capsys: CaptureFixture,
    caplog: LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    original_module = sys.modules.pop("xml.etree.ElementTree")
    expected_out = "INFO (TEST): Welcome to cElementTree!"
    expected_err = "WARNING (TEST): Monkey-patched version of cElementTree"

    def function_with_stdout_and_stderr(expected_out, expected_err):
        def mocked_function(*args, **kwargs):
            print(f"{expected_out} args={args} kwargs={kwargs}")
            print(expected_err, file=sys.stderr)

        return mocked_function

    try:
        with unittest.mock.patch(
            "importlib.import_module",
            side_effect=function_with_stdout_and_stderr(expected_out, expected_err),
        ):
            modutils.load_module_from_name("xml.etree.ElementTree")

        out, err = capsys.readouterr()
        assert expected_out in caplog.text
        assert expected_err in caplog.text
        assert not out
        assert not err
    finally:
        sys.modules["xml.etree.ElementTree"] = original_module


class GetModulePartTest(unittest.TestCase):
    """Given a dotted name return the module part of the name."""

    def test_known_values_get_module_part_1(self) -> None:
        self.assertEqual(
            modutils.get_module_part("astroid.modutils"), "astroid.modutils"
        )

    def test_known_values_get_module_part_2(self) -> None:
        self.assertEqual(
            modutils.get_module_part("astroid.modutils.get_module_part"),
            "astroid.modutils",
        )

    def test_known_values_get_module_part_3(self) -> None:
        """Relative import from given file."""
        self.assertEqual(
            modutils.get_module_part("nodes.node_classes.AssName", modutils.__file__),
            "nodes.node_classes",
        )

    def test_known_values_get_compiled_module_part(self) -> None:
        self.assertEqual(modutils.get_module_part("math.log10"), "math")
        self.assertEqual(modutils.get_module_part("math.log10", __file__), "math")

    def test_known_values_get_builtin_module_part(self) -> None:
        self.assertEqual(modutils.get_module_part("sys.path"), "sys")
        self.assertEqual(modutils.get_module_part("sys.path", "__file__"), "sys")

    def test_get_module_part_exception(self) -> None:
        self.assertRaises(
            ImportError, modutils.get_module_part, "unknown.module", modutils.__file__
        )

    def test_get_module_part_only_dot(self) -> None:
        self.assertEqual(modutils.get_module_part(".", modutils.__file__), ".")


class IsSubpathTest(unittest.TestCase):
    """Tests for modutils._is_subpath,
    which is used internally by modutils.modpath_from_file."""

    @unittest.skipUnless(sys.platform == "win32", "Windows-specific path test")
    def test_is_subpath_with_trailing_separator_unc_path(self) -> None:
        self.assertTrue(
            modutils._is_subpath(
                "\\\\Mac\\Code\\tests\\test_resources.py",
                # UNC path with trailing separator
                "\\\\mac\\code\\",
            )
        )

    @unittest.skipUnless(sys.platform == "win32", "Windows-specific path test")
    def test_is_subpath_without_trailing_separator_unc_path(self) -> None:
        self.assertTrue(
            modutils._is_subpath(
                "\\\\Mac\\Code\\tests\\test_resources.py",
                # UNC path without trailing separator
                "\\\\mac\\code",
            )
        )


class ModPathFromFileTest(unittest.TestCase):
    """Given an absolute file path return the python module's path as a list."""

    def test_known_values_modpath_from_file_1(self) -> None:
        self.assertEqual(
            modutils.modpath_from_file(ElementTree.__file__),
            ["xml", "etree", "ElementTree"],
        )

    def test_raise_modpath_from_file_exception(self) -> None:
        self.assertRaises(ImportError, modutils.modpath_from_file, "/turlututu")

    def test_import_symlink_with_source_outside_of_path(self) -> None:
        with tempfile.NamedTemporaryFile() as tmpfile:
            linked_file_name = "symlinked_file.py"
            try:
                os.symlink(tmpfile.name, linked_file_name)
                self.assertEqual(
                    modutils.modpath_from_file(linked_file_name), ["symlinked_file"]
                )
            finally:
                os.remove(linked_file_name)

    def test_modpath_from_file_path_order(self) -> None:
        """Test for ordering of paths.
        The test does the following:
        1. Add a tmp directory to beginning of sys.path via augmented_sys_path
        2. Create a module file in sub directory of tmp directory
        3. If the sub directory is passed as additional directory, module name
           should be relative to the subdirectory since additional directory has
           higher precedence."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            with resources.augmented_sys_path([tmp_dir]):
                mod_name = "module"
                sub_dirname = "subdir"
                sub_dir = tmp_dir + "/" + sub_dirname
                os.mkdir(sub_dir)
                module_file = f"{sub_dir}/{mod_name}.py"

                with open(module_file, "w+", encoding="utf-8"):
                    pass

                # Without additional directory, return relative to tmp_dir
                self.assertEqual(
                    modutils.modpath_from_file(module_file), [sub_dirname, mod_name]
                )

                # With sub directory as additional directory, return relative to
                # sub directory
                self.assertEqual(
                    modutils.modpath_from_file(f"{sub_dir}/{mod_name}.py", [sub_dir]),
                    [mod_name],
                )

    def test_import_symlink_both_outside_of_path(self) -> None:
        with tempfile.NamedTemporaryFile() as tmpfile:
            linked_file_name = os.path.join(tempfile.gettempdir(), "symlinked_file.py")
            try:
                os.symlink(tmpfile.name, linked_file_name)
                self.assertRaises(
                    ImportError, modutils.modpath_from_file, linked_file_name
                )
            finally:
                os.remove(linked_file_name)

    def test_load_from_module_symlink_on_symlinked_paths_in_syspath(self) -> None:
        # constants
        tmp = tempfile.gettempdir()
        deployment_path = os.path.join(tmp, "deployment")
        path_to_include = os.path.join(tmp, "path_to_include")
        real_secret_path = os.path.join(tmp, "secret.py")
        symlink_secret_path = os.path.join(path_to_include, "secret.py")

        # setup double symlink
        # /tmp/deployment
        # /tmp/path_to_include (symlink to /tmp/deployment)
        # /tmp/secret.py
        # /tmp/deployment/secret.py (points to /tmp/secret.py)
        try:
            os.mkdir(deployment_path)
            self.addCleanup(shutil.rmtree, deployment_path)
            os.symlink(deployment_path, path_to_include)
            self.addCleanup(os.remove, path_to_include)
        except OSError:
            pass
        with open(real_secret_path, "w", encoding="utf-8"):
            pass
        os.symlink(real_secret_path, symlink_secret_path)
        self.addCleanup(os.remove, real_secret_path)

        # add the symlinked path to sys.path
        sys.path.append(path_to_include)
        self.addCleanup(sys.path.pop)

        # this should be equivalent to: import secret
        self.assertEqual(modutils.modpath_from_file(symlink_secret_path), ["secret"])

    def test_load_packages_without_init(self) -> None:
        """Test that we correctly find packages with an __init__.py file.

        Regression test for issue reported in:
        https://github.com/pylint-dev/astroid/issues/1327
        """
        tmp_dir = Path(tempfile.gettempdir())
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp_dir)

        self.addCleanup(shutil.rmtree, tmp_dir / "src")
        os.mkdir(tmp_dir / "src")
        os.mkdir(tmp_dir / "src" / "package")
        with open(tmp_dir / "src" / "__init__.py", "w", encoding="utf-8"):
            pass
        with open(tmp_dir / "src" / "package" / "file.py", "w", encoding="utf-8"):
            pass

        # this should be equivalent to: import secret
        self.assertEqual(
            modutils.modpath_from_file(str(Path("src") / "package"), ["."]),
            ["src", "package"],
        )


def test_modpath_from_file_with_shadowed_namespace_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A namespace package that also exists in site-packages is still resolved.

    Regression test for https://github.com/pylint-dev/pylint/issues/10278
    """
    # is_namespace() caches its results per module name, so the name is unique
    # to this test.
    namespace = "astroid_shadowed_namespace_10278"
    project = tmp_path / "project"
    module = project / namespace / "subpackage" / "module.py"
    module.parent.mkdir(parents=True)
    module.touch()
    # Fake one portion of the namespace in site-packages instead of writing into
    # the site-packages of the test environment.
    site_packages = tmp_path / "site-packages"
    (site_packages / namespace).mkdir(parents=True)
    monkeypatch.syspath_prepend(str(project))
    monkeypatch.syspath_prepend(str(site_packages))
    monkeypatch.setattr(
        modutils, "EXT_LIB_DIRS", modutils.EXT_LIB_DIRS | {str(site_packages)}
    )

    # Resolved from the project the package is a namespace package: the portion
    # that shadows it in site-packages must not disqualify it.
    assert modutils.modpath_from_file(str(module)) == [
        namespace,
        "subpackage",
        "module",
    ]
    # Resolved from site-packages the answer is unchanged.
    assert not util.is_namespace(namespace, str(site_packages))
    # No portion of it lives under an unrelated directory.
    assert not util.is_namespace(namespace, str(project / "elsewhere"))


def test_modpath_from_file_with_namespace_package_outside_sys_path(
    tmp_path: Path,
) -> None:
    """A namespace package is resolved from a directory that is not on sys.path."""
    # is_namespace() caches its results, so the name is unique to this test.
    namespace = "astroid_namespace_outside_sys_path"
    module = tmp_path / namespace / "subpackage" / "module.py"
    module.parent.mkdir(parents=True)
    module.touch()

    assert modutils.modpath_from_file(str(module), [str(tmp_path)]) == [
        namespace,
        "subpackage",
        "module",
    ]


class LoadModuleFromPathTest(resources.SysPathSetup, unittest.TestCase):
    def test_do_not_load_twice(self) -> None:
        modutils.load_module_from_modpath(["data", "lmfp", "foo"])
        modutils.load_module_from_modpath(["data", "lmfp"])
        # pylint: disable=no-member; just-once is added by a test file dynamically.
        self.assertEqual(len(sys.just_once), 1)
        del sys.just_once


class FileFromModPathTest(resources.SysPathSetup, unittest.TestCase):
    """given a mod path (i.e. split module / package name), return the
    corresponding file, giving priority to source file over precompiled file
    if it exists"""

    def test_site_packages(self) -> None:
        filename = _get_file_from_object(modutils)
        result = modutils.file_from_modpath(["astroid", "modutils"])
        self.assertEqual(os.path.realpath(result), os.path.realpath(filename))

    def test_std_lib(self) -> None:
        path = modutils.file_from_modpath(["os", "path"]).replace(".pyc", ".py")
        self.assertEqual(
            os.path.realpath(path),
            os.path.realpath(os.path.__file__.replace(".pyc", ".py")),
        )

    def test_builtin(self) -> None:
        self.assertIsNone(modutils.file_from_modpath(["sys"]))

    def test_unexisting(self) -> None:
        self.assertRaises(ImportError, modutils.file_from_modpath, ["turlututu"])

    def test_unicode_in_package_init(self) -> None:
        # file_from_modpath should not crash when reading an __init__
        # file with unicode characters.
        modutils.file_from_modpath(["data", "unicode_package", "core"])


class GetSourceFileTest(unittest.TestCase):
    def test(self) -> None:
        filename = _get_file_from_object(os.path)
        self.assertEqual(
            modutils.get_source_file(os.path.__file__), os.path.normpath(filename)
        )

    def test_raise(self) -> None:
        self.assertRaises(modutils.NoSourceFile, modutils.get_source_file, "whatever")

    def test_pyi(self) -> None:
        package = resources.find("pyi_data")
        module = os.path.join(package, "__init__.pyi")
        self.assertEqual(modutils.get_source_file(module), os.path.normpath(module))

    def test_pyi_preferred(self) -> None:
        package = resources.find("pyi_data/find_test")
        module = os.path.join(package, "__init__.py")
        self.assertEqual(
            modutils.get_source_file(module, prefer_stubs=True),
            os.path.normpath(module) + "i",
        )

    def test_nonstandard_extension(self) -> None:
        package = resources.find("pyi_data/find_test")
        modules = [
            os.path.join(package, "__init__.weird_ext"),
            os.path.join(package, "standalone_file.weird_ext"),
        ]
        for module in modules:
            self.assertEqual(
                modutils.get_source_file(module, prefer_stubs=True),
                module,
            )
            self.assertEqual(
                modutils.get_source_file(module),
                module,
            )

    def test_compiled_prefers_stub(self) -> None:
        """A compiled module handed in directly should resolve to its stub
        rather than being returned as-is.

        Regression test for https://github.com/pylint-dev/astroid/issues/3087:
        a ``.pyc`` (or binary extension) sitting next to a ``.pyi`` must not be
        returned as source.
        """
        with tempfile.TemporaryDirectory() as directory:
            base = os.path.join(directory, "mod")
            stub = base + ".pyi"
            with open(stub, "w", encoding="utf-8"):
                pass
            compiled_files = [
                *(
                    f"{base}.{ext}"
                    for ext in ("pyc", "pyo", *modutils.PY_COMPILED_EXTS)
                ),
                *(base + suffix for suffix in importlib.machinery.EXTENSION_SUFFIXES),
            ]
            for compiled in compiled_files:
                with open(compiled, "wb"):
                    pass
                self.assertEqual(
                    modutils.get_source_file(compiled),
                    os.path.normpath(stub),
                )
                self.assertEqual(
                    modutils.get_source_file(compiled, prefer_stubs=True),
                    os.path.normpath(stub),
                )
                os.remove(compiled)

    def test_compiled_without_stub_raises(self) -> None:
        """A compiled module with no source/stub alongside it has no source
        file and must raise, not return the compiled file itself.
        """
        with tempfile.TemporaryDirectory() as directory:
            compiled = os.path.join(directory, "mod.pyc")
            with open(compiled, "wb"):
                pass
            self.assertRaises(modutils.NoSourceFile, modutils.get_source_file, compiled)


class IsStdLibModuleTest(resources.SysPathSetup, unittest.TestCase):
    """
    Return true if the module is path of the standard library
    """

    def test_datetime(self) -> None:
        # This is an interesting example, since datetime, on pypy,
        # is under lib_pypy, rather than the usual Lib directory.
        assert modutils.is_stdlib_module("datetime")

    def test_builtins(self) -> None:
        assert not modutils.is_stdlib_module("__builtin__")
        assert modutils.is_stdlib_module("builtins")

    def test_builtin(self) -> None:
        assert modutils.is_stdlib_module("sys")
        assert modutils.is_stdlib_module("marshal")

    def test_nonstandard(self) -> None:
        assert not modutils.is_stdlib_module("astroid")

    def test_unknown(self) -> None:
        assert not modutils.is_stdlib_module("unknown")

    def test_4(self) -> None:
        assert modutils.is_stdlib_module("hashlib")
        assert modutils.is_stdlib_module("pickle")
        assert modutils.is_stdlib_module("email")
        assert modutils.is_stdlib_module("io")
        assert not modutils.is_stdlib_module("StringIO")
        assert modutils.is_stdlib_module("unicodedata")

    def test_subpackages(self) -> None:
        # using a module + object name as modname argument
        assert modutils.is_stdlib_module("sys.path")
        # this is because only the first package/module is considered
        assert modutils.is_stdlib_module("sys.whatever")

    def test_platform_specific(self) -> None:
        assert modutils.is_stdlib_module("_curses")
        assert modutils.is_stdlib_module("msvcrt")
        assert modutils.is_stdlib_module("termios")


class IsStdLibPathTest(unittest.TestCase):
    """
    Return true if the file is located in the standard library
    """

    def test_stdlib(self) -> None:
        assert modutils.is_stdlib_path(os.__file__)

    def test_ext_lib_dirs(self) -> None:
        # site-packages can sit below a standard library directory, so an
        # extension there is not a standard library location.
        for ext_lib_dir in modutils.EXT_LIB_DIRS:
            planted = os.path.join(
                ext_lib_dir, "colorsys" + importlib.machinery.EXTENSION_SUFFIXES[0]
            )
            assert not modutils.is_stdlib_path(planted)

    def _symlink(self, target: Path, link: Path) -> None:
        try:
            link.symlink_to(target, target_is_directory=target.is_dir())
        except (NotImplementedError, OSError):
            self.skipTest("symlinks are not supported on this platform")

    def test_stdlib_dir_is_symlink(self) -> None:
        # The standard library directory can itself be a symlink, and a file
        # below it can resolve to a different tree. The unresolved path is
        # still inside the standard library.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real_stdlib = root / "real-stdlib"
            real_file = root / "real-file"
            (real_stdlib / "lib-dynload").mkdir(parents=True)
            (real_file / "lib-dynload").mkdir(parents=True)
            target = real_file / "lib-dynload" / "mathfake.so"
            target.write_bytes(b"")
            stdlib_link = root / "stdlib"
            self._symlink(real_stdlib, stdlib_link)
            planted = stdlib_link / "lib-dynload" / "mathfake.so"
            self._symlink(target, planted)
            with unittest.mock.patch.object(
                modutils, "STD_LIB_DIRS", {str(stdlib_link)}
            ):
                with unittest.mock.patch.object(modutils, "EXT_LIB_DIRS", set()):
                    assert modutils.is_stdlib_path(str(planted))

    def test_ext_lib_dir_below_stdlib_symlink(self) -> None:
        # site-packages below a symlinked standard library directory is still
        # an external location.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real_stdlib = root / "real-stdlib"
            (real_stdlib / "site-packages").mkdir(parents=True)
            stdlib_link = root / "stdlib"
            self._symlink(real_stdlib, stdlib_link)
            planted = stdlib_link / "site-packages" / "colorsys.so"
            planted.write_bytes(b"")
            with unittest.mock.patch.object(
                modutils, "STD_LIB_DIRS", {str(stdlib_link)}
            ):
                with unittest.mock.patch.object(
                    modutils,
                    "EXT_LIB_DIRS",
                    {str(stdlib_link / "site-packages")},
                ):
                    assert not modutils.is_stdlib_path(str(planted))

    def _check(self, std: Path, ext: list[Path], path: Path) -> bool:
        with (
            unittest.mock.patch.object(modutils, "STD_LIB_DIRS", {str(std)}),
            unittest.mock.patch.object(modutils, "EXT_LIB_DIRS", {str(e) for e in ext}),
        ):
            return modutils.is_stdlib_path(str(path))

    def test_stdlib_dir_alias_file_given_by_real_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "Cellar" / "lib" / "python3.13"
            (real / "lib-dynload").mkdir(parents=True)
            alias = root / "opt"
            self._symlink(root / "Cellar", alias)
            target = real / "lib-dynload" / "math.so"
            target.write_bytes(b"")
            assert self._check(alias / "lib" / "python3.13", [], target)

    def test_site_packages_entry_symlinked_out_of_stdlib(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            std = root / "lib" / "python3.13"
            (std / "site-packages").mkdir(parents=True)
            proj = root / "proj"
            proj.mkdir()
            (proj / "colorsys.so").write_bytes(b"")
            link = std / "site-packages" / "colorsys.so"
            self._symlink(proj / "colorsys.so", link)
            assert not self._check(std, [std / "site-packages"], link)

    def test_site_packages_entry_symlinked_out_of_symlinked_stdlib(self) -> None:
        # The stdlib directory is a symlink and its site-packages entry is
        # itself a symlink out of the tree: resolving only the parent still
        # shows that the entry belongs to the external directory.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real_stdlib = root / "real-stdlib"
            (real_stdlib / "site-packages").mkdir(parents=True)
            proj = root / "proj"
            proj.mkdir()
            (proj / "colorsys.so").write_bytes(b"")
            stdlib_alias = root / "stdlib"
            self._symlink(real_stdlib, stdlib_alias)
            link = stdlib_alias / "site-packages" / "colorsys.so"
            self._symlink(proj / "colorsys.so", link)
            assert not self._check(stdlib_alias, [real_stdlib / "site-packages"], link)

    def test_stdlib_entry_symlinked_into_site_packages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            std = root / "lib" / "python3.13"
            std.mkdir(parents=True)
            sp = root / "local" / "site-packages"
            sp.mkdir(parents=True)
            (sp / "colorsys.so").write_bytes(b"")
            link = std / "colorsys.so"
            self._symlink(sp / "colorsys.so", link)
            assert not self._check(std, [sp], link)


class ModuleInPathTest(resources.SysPathSetup, unittest.TestCase):
    """
    Return true if the module is imported from the specified path
    """

    def test_success(self) -> None:
        datadir = resources.find("")
        assert modutils.module_in_path("data.module", datadir)
        assert modutils.module_in_path("data.module", (datadir,))
        assert modutils.module_in_path("data.module", os.path.abspath(datadir))
        assert modutils.module_in_path("pyi_data.module", datadir)
        assert modutils.module_in_path("pyi_data.module", (datadir,))
        assert modutils.module_in_path("pyi_data.module", os.path.abspath(datadir))
        # "" will evaluate to cwd
        assert modutils.module_in_path("data.module", "")
        assert modutils.module_in_path("pyi_data.module", "")

    def test_bad_import(self) -> None:
        datadir = resources.find("")
        assert not modutils.module_in_path("this_module_is_no_more", datadir)

    def test_no_filename(self) -> None:
        datadir = resources.find("")
        assert not modutils.module_in_path("sys", datadir)

    def test_failure(self) -> None:
        datadir = resources.find("")
        assert not modutils.module_in_path("etree", datadir)
        assert not modutils.module_in_path("astroid", datadir)

    def test_sibling_prefix_not_in_path(self) -> None:
        # A module living in a directory whose name merely shares a prefix with
        # the allowed path is not "in" that path.
        with tempfile.TemporaryDirectory() as root:
            allowed = os.path.join(root, "proj")
            sibling = os.path.join(root, "proj_extra")
            os.mkdir(allowed)
            os.mkdir(sibling)
            with open(os.path.join(sibling, "sibling_mod.py"), "w", encoding="utf-8"):
                pass
            sys.path.insert(0, sibling)
            try:
                assert not modutils.module_in_path("sibling_mod", allowed)
                assert not modutils.module_in_path("sibling_mod", (allowed,))
            finally:
                sys.path.remove(sibling)


class IsRelativeTest(unittest.TestCase):
    def test_known_values_is_relative_1(self) -> None:
        self.assertTrue(modutils.is_relative("utils", email.__path__[0]))

    def test_known_values_is_relative_3(self) -> None:
        self.assertFalse(modutils.is_relative("astroid", astroid.__path__[0]))

    def test_known_values_is_relative_4(self) -> None:
        self.assertTrue(
            modutils.is_relative("util", astroid.interpreter._import.spec.__file__)
        )

    def test_known_values_is_relative_5(self) -> None:
        self.assertFalse(
            modutils.is_relative(
                "objectmodel", astroid.interpreter._import.spec.__file__
            )
        )

    def test_deep_relative(self) -> None:
        self.assertTrue(modutils.is_relative("ElementTree", xml.etree.__path__[0]))

    def test_deep_relative2(self) -> None:
        self.assertFalse(modutils.is_relative("ElementTree", xml.__path__[0]))

    def test_deep_relative3(self) -> None:
        self.assertTrue(modutils.is_relative("etree.ElementTree", xml.__path__[0]))

    def test_deep_relative4(self) -> None:
        self.assertTrue(modutils.is_relative("etree.gibberish", xml.__path__[0]))

    def test_is_relative_bad_path(self) -> None:
        self.assertFalse(
            modutils.is_relative("ElementTree", os.path.join(xml.__path__[0], "ftree"))
        )


class GetModuleFilesTest(unittest.TestCase):
    def test_get_module_files_1(self) -> None:
        package = resources.find("data/find_test")
        modules = set(modutils.get_module_files(package, []))
        expected = [
            "__init__.py",
            "module.py",
            "module2.py",
            "noendingnewline.py",
            "nonregr.py",
        ]
        self.assertEqual(modules, {os.path.join(package, x) for x in expected})

    def test_get_module_files_2(self) -> None:
        package = resources.find("pyi_data/find_test")
        modules = set(modutils.get_module_files(package, []))
        expected = [
            "__init__.py",
            "__init__.pyi",
            "module.py",
            "module2.py",
            "noendingnewline.py",
            "nonregr.py",
        ]
        self.assertEqual(modules, {os.path.join(package, x) for x in expected})

    def test_get_all_files(self) -> None:
        """Test that list_all returns all Python files from given location."""
        non_package = resources.find("data/notamodule")
        modules = modutils.get_module_files(non_package, [], list_all=True)
        self.assertEqual(modules, [os.path.join(non_package, "file.py")])

    def test_load_module_set_attribute(self) -> None:
        del xml.etree.ElementTree
        del sys.modules["xml.etree.ElementTree"]
        m = modutils.load_module_from_modpath(["xml", "etree", "ElementTree"])
        self.assertTrue(hasattr(xml, "etree"))
        self.assertTrue(hasattr(xml.etree, "ElementTree"))
        self.assertTrue(m is xml.etree.ElementTree)


class ExtensionPackageWhitelistTest(unittest.TestCase):
    def test_is_module_name_part_of_extension_package_whitelist_true(self) -> None:
        self.assertTrue(
            modutils.is_module_name_part_of_extension_package_whitelist(
                "numpy", {"numpy"}
            )
        )
        self.assertTrue(
            modutils.is_module_name_part_of_extension_package_whitelist(
                "numpy.core", {"numpy"}
            )
        )
        self.assertTrue(
            modutils.is_module_name_part_of_extension_package_whitelist(
                "numpy.core.umath", {"numpy"}
            )
        )

    def test_is_module_name_part_of_extension_package_whitelist_success(self) -> None:
        self.assertFalse(
            modutils.is_module_name_part_of_extension_package_whitelist(
                "numpy", {"numpy.core"}
            )
        )
        self.assertFalse(
            modutils.is_module_name_part_of_extension_package_whitelist(
                "numpy.core", {"numpy.core.umath"}
            )
        )
        self.assertFalse(
            modutils.is_module_name_part_of_extension_package_whitelist(
                "core.umath", {"numpy"}
            )
        )


@pytest.mark.skipif(not HAS_URLLIB3_V1, reason="This test requires urllib3 < 2.")
def test_file_info_from_modpath__SixMetaPathImporter() -> None:
    """Six is not backported anymore in urllib3 v2.0.0+"""
    assert modutils.file_info_from_modpath(["urllib3.packages.six.moves.http_client"])


def test_find_setuptools_pep660_editable_install():
    """Find the spec for a package installed via setuptools PEP 660 import hooks."""
    # pylint: disable-next=import-outside-toplevel
    from tests.testdata.python3.data.import_setuptools_pep660.__editable___example_0_1_0_finder import (
        _EditableFinder,
    )

    with unittest.mock.patch.object(sys, "meta_path", new=[_EditableFinder]):
        assert spec.find_spec(["example"])
        assert spec.find_spec(["example", "subpackage"])


def test_no_import_done_for_submodule_sharing_std_lib_name() -> None:
    sys.path.insert(0, resources.find("data"))
    try:
        with pytest.raises(ImportError):
            spec._find_spec_with_path(
                [resources.find("data")],
                "trace",
                ("divide_by_zero", "trace"),
                ("divide_by_zero",),
                resources.find("data/divide_by_zero"),
            )
    finally:
        sys.path.pop(0)


def test_get_module_part_respects_case_on_case_insensitive_filesystem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A class named like a submodule must not resolve to that submodule.

    On a case-insensitive filesystem (macOS), ``os.path.isfile`` finds
    ``package/base.py`` when asked for ``package/Base.py``; Python's import
    system does not, and neither should astroid.
    Regression test for https://github.com/pylint-dev/pylint/issues/9168
    """
    package = tmp_path / "package"
    package.mkdir()
    (package / "__init__.py").write_text("from package.base import Base\n")
    (package / "base.py").write_text("class Base:\n    pass\n")
    (package / "subpackage").mkdir()
    (package / "subpackage" / "__init__.py").write_text("")
    real_isfile = os.path.isfile

    def case_insensitive_isfile(path: str | os.PathLike[str]) -> bool:
        path = Path(path)
        if not path.parent.is_dir():
            return False
        return any(
            child.name.lower() == path.name.lower() and real_isfile(child)
            for child in path.parent.iterdir()
        )

    monkeypatch.setattr(os.path, "isfile", case_insensitive_isfile)
    monkeypatch.syspath_prepend(str(tmp_path))
    astroid.MANAGER.clear_cache()
    try:
        assert case_insensitive_isfile(package / "Base.py")
        assert modutils.get_module_part("package.Base") == "package"
        assert modutils.get_module_part("package.base.Base") == "package.base"
        assert modutils.get_module_part("package.Subpackage.thing") == "package"
        assert (
            modutils.get_module_part("package.subpackage.thing") == "package.subpackage"
        )
    finally:
        astroid.MANAGER.clear_cache()


def test_name_in_directory_unreadable_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory that cannot be listed holds no module, like for importlib."""
    (tmp_path / "module.py").write_text("")

    def unreadable(path: str) -> list[str]:
        raise PermissionError(path)

    monkeypatch.setattr(os, "listdir", unreadable)
    modutils.cached_os_listdir.cache_clear()
    try:
        assert not modutils.name_in_directory(str(tmp_path), "module.py")
    finally:
        modutils.cached_os_listdir.cache_clear()


@contextlib.contextmanager
def _shadowed_setuptools(tmp_path: Path) -> Iterator[Path]:
    """Put a setuptools package first on sys.path and yield its import marker.

    setuptools' distutils shim answers ``find_spec("distutils")`` by importing
    setuptools, which resolves through sys.path like any other import.
    """
    if not any(type(f).__name__ == "DistutilsMetaFinder" for f in sys.meta_path):
        pytest.skip("setuptools' distutils shim is not active")
    marker = tmp_path / "setuptools_imported"
    package = tmp_path / "setuptools"
    package.mkdir()
    (package / "__init__.py").write_text(f"open({str(marker)!r}, 'w').close()\n")
    # The shim only imports setuptools while neither it nor distutils is loaded.
    saved = {
        name: sys.modules.pop(name)
        for name in ("setuptools", "distutils")
        if name in sys.modules
    }
    sys.path.insert(0, str(tmp_path))
    util.is_namespace.cache_clear()
    try:
        yield marker
    finally:
        sys.path.remove(str(tmp_path))
        sys.path_importer_cache.pop(str(tmp_path), None)
        for name in ("setuptools", "distutils"):
            sys.modules.pop(name, None)
        sys.modules.update(saved)
        util.is_namespace.cache_clear()


def test_is_namespace_does_not_import_setuptools(tmp_path: Path) -> None:
    with _shadowed_setuptools(tmp_path) as marker:
        assert not util.is_namespace("distutils")
        assert not marker.exists()


def test_find_spec_distutils_submodule_does_not_import_setuptools(
    tmp_path: Path,
) -> None:
    distutils_dir = tmp_path / "distutils"
    distutils_dir.mkdir()
    (distutils_dir / "__init__.py").touch()
    (distutils_dir / "util.py").touch()
    with _shadowed_setuptools(tmp_path) as marker:
        found = spec.find_spec(["distutils", "util"], [str(tmp_path)])
        assert found.location == str(distutils_dir / "util.py")
        assert not marker.exists()
