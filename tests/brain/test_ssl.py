# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Tests for the ssl brain."""

import _ssl
import sys
from collections.abc import Iterator

import pytest

from astroid import bases, nodes, parse
from astroid.brain.brain_ssl import _protocols_import
from astroid.const import PY312_PLUS
from astroid.exceptions import InferenceError
from astroid.manager import AstroidManager


@pytest.fixture
def fresh_ssl_brain() -> Iterator[None]:
    """Rebuild ``ssl`` and ``_ssl`` after the test changed the live ``_ssl``."""
    AstroidManager().clear_cache()
    yield
    AstroidManager().clear_cache()


def test_ssl_brain() -> None:
    """Test ssl brain transform."""
    module = parse("""
    import ssl
    ssl.PROTOCOL_TLS
    ssl.VerifyMode
    ssl.TLSVersion
    ssl.VerifyMode.CERT_REQUIRED
    """)
    inferred_protocol = next(module.body[1].value.infer())
    assert isinstance(inferred_protocol, nodes.Const)

    inferred_verifymode = next(module.body[2].value.infer())
    assert isinstance(inferred_verifymode, nodes.ClassDef)
    assert inferred_verifymode.name == "VerifyMode"
    assert len(inferred_verifymode.bases) == 1

    # Check that VerifyMode correctly inherits from enum.IntEnum
    int_enum = next(inferred_verifymode.bases[0].infer())
    assert isinstance(int_enum, nodes.ClassDef)
    assert int_enum.name == "IntEnum"
    assert int_enum.parent.name == "enum"

    # TLSVersion is inferred from the main module, not from the brain
    inferred_tlsversion = next(module.body[3].value.infer())
    assert isinstance(inferred_tlsversion, nodes.ClassDef)
    assert inferred_tlsversion.name == "TLSVersion"

    # TLSVersion is inferred from the main module, not from the brain
    inferred_cert_required = next(module.body[4].value.infer())
    assert isinstance(inferred_cert_required, bases.Instance)
    assert inferred_cert_required._proxied.name == "CERT_REQUIRED"


@pytest.mark.skipif(not PY312_PLUS, reason="Uses new 3.12 constant")
def test_ssl_brain_py312() -> None:
    """Test ssl brain transform."""
    module = parse("""
    import ssl
    ssl.OP_LEGACY_SERVER_CONNECT
    ssl.Options.OP_LEGACY_SERVER_CONNECT
    """)

    inferred_constant = next(module.body[1].value.infer())
    assert isinstance(inferred_constant, nodes.Const)

    inferred_instance = next(module.body[2].value.infer())
    assert isinstance(inferred_instance, bases.Instance)


@pytest.mark.usefixtures("fresh_ssl_brain")
@pytest.mark.parametrize(
    "name", ["PROTOCOL_TLSv1", "PROTOCOL_TLSv1_1", "PROTOCOL_TLSv1_2"]
)
def test_ssl_brain_fixed_version_protocol(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """A fixed-version protocol is a constant when ``_ssl`` defines it."""
    monkeypatch.setattr(_ssl, name, 3, raising=False)
    module = parse(f"""
    import ssl
    ssl.{name}
    """)
    inferred = next(module.body[1].value.infer())
    assert isinstance(inferred, nodes.Const)


@pytest.mark.usefixtures("fresh_ssl_brain")
@pytest.mark.parametrize(
    "name", ["PROTOCOL_TLSv1", "PROTOCOL_TLSv1_1", "PROTOCOL_TLSv1_2"]
)
def test_ssl_brain_without_fixed_version_protocol(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """OpenSSL 4.0 removed the fixed-version TLS methods, so ``_ssl`` has no
    constant for them and neither should ``ssl``.
    """
    monkeypatch.delattr(_ssl, name, raising=False)
    module = parse(f"""
    import ssl
    ssl.{name}
    ssl.PROTOCOL_SSLv23
    """)
    with pytest.raises(InferenceError):
        next(module.body[1].value.infer())
    inferred = next(module.body[2].value.infer())
    assert isinstance(inferred, nodes.Const)


def test_ssl_brain_without_ssl_module(monkeypatch: pytest.MonkeyPatch) -> None:
    """Python can be built without the ``_ssl`` module."""
    monkeypatch.setitem(sys.modules, "_ssl", None)
    assert _protocols_import() == (
        "from _ssl import PROTOCOL_SSLv23, PROTOCOL_TLSv1, PROTOCOL_TLSv1_1, "
        "PROTOCOL_TLSv1_2, PROTOCOL_TLS, PROTOCOL_TLS_CLIENT, PROTOCOL_TLS_SERVER"
    )


@pytest.mark.skipif(not PY312_PLUS, reason="Removed in 3.12")
def test_ssl_brain_without_rand_pseudo_bytes() -> None:
    """``ssl.RAND_pseudo_bytes`` was removed in Python 3.12."""
    module = parse("""
    import ssl
    ssl.RAND_pseudo_bytes
    """)
    with pytest.raises(InferenceError):
        next(module.body[1].value.infer())


@pytest.mark.skipif(PY312_PLUS, reason="Removed in 3.12")
def test_ssl_brain_rand_pseudo_bytes() -> None:
    """``ssl.RAND_pseudo_bytes`` exists before Python 3.12."""
    module = parse("""
    import ssl
    ssl.RAND_pseudo_bytes
    """)
    inferred = next(module.body[1].value.infer())
    assert isinstance(inferred, nodes.FunctionDef)
