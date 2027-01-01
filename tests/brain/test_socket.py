# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Unit Tests for the socket brain module."""

import socket

import pytest

from astroid import builder, nodes


@pytest.mark.parametrize(
    "enum_name, base",
    [
        ("AddressFamily", "enum.IntEnum"),
        ("SocketKind", "enum.IntEnum"),
        ("MsgFlag", "enum.IntFlag"),
        ("AddressInfo", "enum.IntFlag"),
    ],
)
def test_enum(enum_name: str, base: str) -> None:
    """Tests that the enums socket creates with _convert_() are visible."""
    node = builder.extract_node(f"""
        import socket
        socket.{enum_name}
        """)

    node_inf = node.inferred()[0]
    assert isinstance(node_inf, nodes.ClassDef)
    assert node_inf.is_subtype_of(base)
    assert node_inf.qname() == f"socket.{enum_name}"
    members = {target.name for member in node_inf.body for target in member.targets}
    assert members == set(getattr(socket, enum_name).__members__)


def test_import_from() -> None:
    """``from socket import AddressFamily`` resolves to the enum class."""
    node = builder.extract_node("""
        from socket import AddressFamily, SocketKind
        AddressFamily.AF_INET.value, SocketKind.SOCK_STREAM.value #@
        """)
    family, kind = node.inferred()[0].elts
    assert family.inferred()[0].value == socket.AF_INET
    assert kind.inferred()[0].value == socket.SOCK_STREAM
