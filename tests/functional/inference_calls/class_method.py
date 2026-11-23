# Tests for class method calls, both instance and with the class.
class A:
    @classmethod
    def method(cls, x):
        return x

A.method(42)  # inferred: Const(value=42)
A().method(42)  # inferred: Const(value=42)
