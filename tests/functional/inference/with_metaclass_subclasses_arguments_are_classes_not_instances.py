class A(type):
    def test(cls):
        return cls
import six
class B(six.with_metaclass(A)):
    pass

B.test()  # inferred: ClassDef(name='B')
