class A(object):
    def __iadd__(self, other): return other
f = A()
f += A()  # inferred: Instance(name='A')
