class A(object):
    def __add__(self, other): return other
class B(A): pass
B() + A()  # inferred: Instance(name='A')
