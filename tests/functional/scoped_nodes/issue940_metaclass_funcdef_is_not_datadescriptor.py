class BaseMeta(type):
    def __members__(cls):
        return ['a', 'property']
class Parent(metaclass=BaseMeta):
    @property
    def __members__(cls):
        return BaseMeta.__members__()
class Derived(Parent):
    pass
Derived.__members__  # inferred: Property(name='__members__', parent=ClassDef(name='Parent'))
