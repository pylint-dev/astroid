class A(type):
    def __call__(cls):
        cls  # inferred: ClassDef(name='A')
class B(object):
    def __call__(cls):
        cls  # inferred: Instance(name='B')
