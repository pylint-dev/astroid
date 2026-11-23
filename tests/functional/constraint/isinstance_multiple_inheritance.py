# Test constraint for an object that inherits from more than one parent class.
class A:
    pass

class B:
    pass

class C(A, B):
    pass

x = C()

if isinstance(x, C):
    x  # inferred: Instance(name='C', _proxied=ClassDef(name='C'))

if isinstance(x, A):
    x  # inferred: Instance(name='C', _proxied=ClassDef(name='C'))

if isinstance(x, B):
    x  # inferred: Instance(name='C', _proxied=ClassDef(name='C'))
