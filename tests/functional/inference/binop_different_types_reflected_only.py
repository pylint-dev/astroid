class A(object):
    pass
class B(object):
    def __radd__(self, other):
        return other
A() + B()  # inferred: Instance(name='A')
