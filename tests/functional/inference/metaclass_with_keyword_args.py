class TestMetaKlass(type):
    def __new__(mcs, name, bases, ns, kwo_arg):
        return super().__new__(mcs, name, bases, ns)

class TestKlass(metaclass=TestMetaKlass, kwo_arg=42):  # inferred: ClassDef(name='TestKlass')
    pass
