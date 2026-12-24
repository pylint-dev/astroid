# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Astroid hooks for inspect, which builds its CO_* flags in a loop over dis.COMPILER_FLAG_NAMES."""

from astroid import nodes
from astroid.brain.helpers import register_module_extender
from astroid.builder import parse
from astroid.manager import AstroidManager


def _inspect_transform() -> nodes.Module:
    import dis  # pylint: disable=import-outside-toplevel

    return parse(
        "\n".join(
            f"CO_{name} = {value}" for value, name in dis.COMPILER_FLAG_NAMES.items()
        )
    )


def register(manager: AstroidManager) -> None:
    register_module_extender(manager, "inspect", _inspect_transform)
