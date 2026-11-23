# If 'self' is referenced within a list it should not be bound by it.
#
# Reported in https://github.com/pylint-dev/pylint/issues/4826.
class A:
    def __init__(self):
        for a in [self] + []:
            print(a)  # args[0].inferred: Instance(name='A', _proxied=ClassDef(name='A'))

class B:
    def __init__(self):
        for b in [] + [self]:
            print(b)  # args[0].inferred: Instance(name='B', _proxied=ClassDef(name='B'))
