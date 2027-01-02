# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Astroid hooks for requests.

``requests.packages`` keeps old imports working: a loop over the names of the
packages that requests once vendored puts them in ``locals()``, and their
submodules in ``sys.modules``.
"""

from __future__ import annotations

from astroid import nodes
from astroid.brain.helpers import register_module_extender
from astroid.builder import AstroidBuilder
from astroid.exceptions import AstroidBuildingError
from astroid.manager import AstroidManager

PREFIX = "requests.packages."
PACKAGES = ("urllib3", "idna")


def requests_packages_transform() -> nodes.Module:
    return AstroidBuilder(AstroidManager()).string_build(
        "\n".join(f"import {package}" for package in PACKAGES)
    )


def _requests_packages_fail_hook(modname: str) -> nodes.Module:
    """Build ``urllib3.exceptions`` for ``requests.packages.urllib3.exceptions``."""
    real_name = modname.removeprefix(PREFIX)
    if real_name == modname or real_name.split(".")[0] not in PACKAGES:
        raise AstroidBuildingError(modname=modname)
    return AstroidManager().ast_from_module_name(real_name)


def register(manager: AstroidManager) -> None:
    register_module_extender(manager, "requests.packages", requests_packages_transform)
    manager.register_failed_import_hook(_requests_packages_fail_hook)
