from enum import Enum
class Animal(Enum):
    a = 1
    __members__ = {}
# +1: inferred: Dict(items=[[Const(value='a'), Name(name='a')], [Const(value='__members__'), Name(name='__members__')]], locals={'keys': _})
Animal.__members__
