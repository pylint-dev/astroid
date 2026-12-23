import enum

# +1: inferred['one'].getattr(__class__)[0].is_subtype_of('builtins.int'): True
class MyEnum(enum.IntEnum):  # inferred: ClassDef(name='MyEnum')
    one = 1
