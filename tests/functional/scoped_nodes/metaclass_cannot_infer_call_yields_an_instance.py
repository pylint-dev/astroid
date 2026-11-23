from undefined import Undefined
class Meta(type):
    __call__ = Undefined
class A(metaclass=Meta):
    pass
A()  # inferred: Instance(name='A')
