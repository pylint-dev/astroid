class A(object):
    pass
class B(object): pass
A() + B()  # inferred: util.Uninferable
