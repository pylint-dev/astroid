class A(object): pass
class B(object): pass
class C(A, B): pass
class D(C): pass  # getattr(__bases__)[0]: Tuple(elts=[ClassDef(name='C')])
