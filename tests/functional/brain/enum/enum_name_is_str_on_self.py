from enum import Enum
class TestEnum(Enum):
    def func(self):
        self.name  # inferred: Const(value='')
        self.value  # inferred: util.Uninferable
TestEnum.name  # inferred: Property(name='name')
TestEnum.value  # inferred: Property(name='value', parent=ClassDef(name='Enum'))
