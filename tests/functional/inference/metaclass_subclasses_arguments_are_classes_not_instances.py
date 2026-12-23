class A(type):
    def test(cls):
        return cls
class B(object, metaclass=A):
    pass

B.test()  # inferred: ClassDef(name='B')
