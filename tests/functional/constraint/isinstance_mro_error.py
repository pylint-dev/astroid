# Test that constraint is satisfied when computing the object's
# method resolution order raises an MRO error.
class A():
    pass

class B(A, A):
    pass

x = B()

if isinstance(x, A):
    x  # inferred: Instance(name='B', _proxied=ClassDef(name='B'))
