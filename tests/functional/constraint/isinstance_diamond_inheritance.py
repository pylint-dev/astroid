# Test constraint for an object that inherits from parent classes
# in diamond inheritance.
class A():
    pass

class B(A):
    pass

class C(A):
    pass

class D(B, C):
    pass

x = D()

if isinstance(x, D):
    x  # inferred: Instance(name='D', _proxied=ClassDef(name='D'))

if isinstance(x, B):
    x  # inferred: Instance(name='D', _proxied=ClassDef(name='D'))

if isinstance(x, C):
    x  # inferred: Instance(name='D', _proxied=ClassDef(name='D'))

if isinstance(x, A):
    x  # inferred: Instance(name='D', _proxied=ClassDef(name='D'))
