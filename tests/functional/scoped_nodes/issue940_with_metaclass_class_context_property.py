class BaseMeta(type):
    pass
class Parent(metaclass=BaseMeta):
    @property
    def __members__(self):
        return ['a', 'property']
class Derived(Parent):
    pass
Derived.__members__  # inferred: Property(name='__members__', parent=ClassDef(name='Parent'))
