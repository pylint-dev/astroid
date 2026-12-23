import enum

class Mixin:
    pass

# +1: inferred['one'].getattr(__class__)[0].is_subtype_of('.Mixin'): False
class MyEnum(Mixin, enum.Enum):  # inferred: ClassDef(name='MyEnum')
    one = 1
