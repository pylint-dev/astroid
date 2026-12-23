# Test constraint for an object whose type is equal to the checked type.
class A:
    pass

x = A()

if isinstance(x, A):
    x  # inferred: Instance(name='A', _proxied=ClassDef(name='A'))
