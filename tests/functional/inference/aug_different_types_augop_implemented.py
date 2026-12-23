class A(object):
    def __iadd__(self, other): return other
class B(object): pass
f = A()
f += B()  # inferred: Instance(name='B')
