# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Tests for the plistlib brain."""

import pytest

from astroid import bases, builder, nodes


@pytest.mark.parametrize(
    "code",
    [
        "import plistlib\nplistlib.{name}",
        "from plistlib import {name}\n{name}",
        "import plistlib\nplistlib.PlistFormat.{name}",
    ],
)
@pytest.mark.parametrize("name", ["FMT_XML", "FMT_BINARY"])
def test_plist_format_members(code: str, name: str) -> None:
    node = builder.extract_node(code.format(name=name))
    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], bases.Instance)
    assert inferred[0]._proxied.qname() == f"plistlib.PlistFormat.{name}"


def test_plist_format_enum() -> None:
    node = builder.extract_node("""
    import plistlib
    plistlib.PlistFormat
    """)
    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.ClassDef)
    assert inferred[0].is_subtype_of("enum.Enum")


@pytest.mark.parametrize("name", ["load", "loads", "dump", "dumps"])
def test_plistlib_functions(name: str) -> None:
    node = builder.extract_node(f"""
    import plistlib
    plistlib.{name}
    """)
    inferred = node.inferred()
    assert len(inferred) == 1
    assert isinstance(inferred[0], nodes.FunctionDef)
    assert inferred[0].qname() == f"plistlib.{name}"
