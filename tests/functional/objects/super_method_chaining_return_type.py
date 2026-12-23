# Test that super().method() correctly infers child type.
#
# Regression test for: https://github.com/pylint-dev/astroid/issues/457
class Parent:
    def method(self) -> "Parent":
        return self

class Child(Parent):
    def method(self) -> "Child":
        return super().method()

    def extra(self) -> "Child":
        return self

Child().method().extra()  # inferred: Instance(name='Child', _proxied=ClassDef(name='Child'))
