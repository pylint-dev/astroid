import enum

class MyEnum(enum.Enum):
    a = (1, 2)
    b = [2, 4]
MyEnum.a.value  # inferred: Tuple(elts=[Const(value=1), Const(value=2)])
MyEnum.b.value  # inferred: List(elts=[Const(value=2), Const(value=4)])
