# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Supply the signature of the C implementation of pickle.dump."""

from astroid.brain.helpers import register_module_extender
from astroid.builder import parse
from astroid.manager import AstroidManager
from astroid.nodes import Module


def _pickle_transform() -> Module:
    # https://docs.python.org/3/library/pickle.html#pickle.dump
    return parse("""
    def dump(obj, file, protocol=None, *, fix_imports=True, buffer_callback=None):
        return None
    """)


def register(manager: AstroidManager) -> None:
    register_module_extender(manager, "_pickle", _pickle_transform)
