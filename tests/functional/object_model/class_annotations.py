# Test that the `__annotations__` attribute is available in the class scope
class Test:
    __annotations__  # inferred: util.Uninferable
Test.__annotations__  # inferred: util.Uninferable
