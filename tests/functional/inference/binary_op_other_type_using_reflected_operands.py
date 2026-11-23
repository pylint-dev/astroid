class A(object):
    def __radd__(self, other):
        return other + 42
A() + 1  # inferred: util.Uninferable
1 + A()  # inferred: Const(value=43)
