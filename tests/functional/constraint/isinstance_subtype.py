# Test constraint for an object whose type is a strict subtype of the checked type.
class A:
    pass

class B(A):
    pass

x = B()

if isinstance(x, A):
    x  # inferred: Instance(name='B', _proxied=ClassDef(name='B'))
