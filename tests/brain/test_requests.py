# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

from __future__ import annotations

import unittest

from astroid import builder, nodes
from astroid.exceptions import AstroidBuildingError
from astroid.manager import AstroidManager

try:
    import urllib3  # type: ignore[import]  # pylint: disable=unused-import

    HAS_URLLIB3 = True
except ImportError:
    HAS_URLLIB3 = False


@unittest.skipUnless(HAS_URLLIB3, "This test requires the urllib3 library.")
class RequestsBrainTest(unittest.TestCase):
    """Regression tests for https://github.com/pylint-dev/pylint/issues/4584

    requests itself is not needed: only the name of its module matters.
    """

    def test_attribute(self) -> None:
        """``requests.packages.urllib3`` is ``urllib3``."""
        packages = builder.parse("", "requests.packages")
        (module,) = packages.igetattr("urllib3")
        self.assertIsInstance(module, nodes.Module)
        self.assertEqual(module.name, "urllib3")

    def test_import(self) -> None:
        """The submodules can be imported under both names."""
        node = builder.extract_node("""
        from requests.packages.urllib3.exceptions import InsecureRequestWarning
        InsecureRequestWarning
        """)
        (klass,) = node.infer()
        self.assertIsInstance(klass, nodes.ClassDef)
        self.assertEqual(klass.qname(), "urllib3.exceptions.InsecureRequestWarning")

    def test_missing(self) -> None:
        """Other names that can't be imported are still an error."""
        for name in (
            "requests.packages.missing",
            "requests.packages.urllib3.missing",
            "missing.urllib3",
        ):
            with self.subTest(name=name):
                with self.assertRaises(AstroidBuildingError):
                    AstroidManager().ast_from_module_name(name)
