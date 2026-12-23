# Test that super().method() infers the leaf type in a 3-level chain.
#
# Regression test for:
# https://github.com/pylint-dev/pylint/issues/10807
# https://github.com/pylint-dev/astroid/issues/2852
import typing

class A:
    def method(self) -> typing.Self:
        return self

class B(A):
    def method(self) -> typing.Self:
        return super().method()

class C(B):
    clsattr = 1

C().method()  # inferred: Instance(name='C', _proxied=ClassDef(name='C'))
