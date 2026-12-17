# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Astroid hooks for plistlib, which adds FMT_XML and FMT_BINARY via globals().update()."""

from astroid import nodes
from astroid.brain.helpers import register_module_extender
from astroid.builder import parse
from astroid.manager import AstroidManager


def _plistlib_transform() -> nodes.Module:
    return parse("""
    import enum

    class PlistFormat(enum.Enum):
        FMT_XML = 1
        FMT_BINARY = 2

    FMT_XML = PlistFormat.FMT_XML
    FMT_BINARY = PlistFormat.FMT_BINARY
    """)


def register(manager: AstroidManager) -> None:
    register_module_extender(manager, "plistlib", _plistlib_transform)
