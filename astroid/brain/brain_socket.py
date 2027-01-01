# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Astroid hooks for the socket library.

The socket module generates the 'AddressFamily', 'SocketKind', 'MsgFlag' and
'AddressInfo' enums dynamically using the IntEnum._convert_() and
IntFlag._convert_() classmethods, which modify the module globals. Astroid is
unable to handle this type of code.

Without these hooks, the following are erroneously triggered by Pylint:
    * E0611: No name 'AddressFamily' in module 'socket' (no-name-in-module)
    * E1101: Module 'socket' has no 'SocketKind' member (no-member)

The members differ between operating systems and platforms, so they are read
from the socket module of the running interpreter.
"""

from astroid import nodes
from astroid.brain.helpers import register_module_extender
from astroid.builder import parse
from astroid.manager import AstroidManager

_SOCKET_ENUMS = (
    ("AddressFamily", "IntEnum"),
    ("SocketKind", "IntEnum"),
    ("MsgFlag", "IntFlag"),
    ("AddressInfo", "IntFlag"),
)


def _socket_enums_transform() -> nodes.Module:
    """Generates the AST for the enums created by IntEnum/IntFlag._convert_()."""
    # Imported here so that importing astroid works on a Python built without _socket.
    import socket  # pylint: disable=import-outside-toplevel

    code = "import enum\n"
    for name, base in _SOCKET_ENUMS:
        code += f"class {name}(enum.{base}):\n"
        # __members__ also lists aliases such as AF_ROUTE on Linux.
        for member, value in getattr(socket, name).__members__.items():
            code += f"    {member} = {value.value}\n"
    return parse(code)


def register(manager: AstroidManager) -> None:
    register_module_extender(manager, "socket", _socket_enums_transform)
