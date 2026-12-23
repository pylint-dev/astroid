from enum import Enum
class TrickyEnum(Enum):
    name = 1
    value = 2

    def func(self):
        self.name  # inferred: Instance(name='name')
        self.value  # inferred: Instance(name='value')
TrickyEnum.name  # inferred: Instance(name='name')
TrickyEnum.value  # inferred: Instance(name='value')
