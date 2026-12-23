import enum

# +2: inferred: ClassDef(name='Error', locals={'err': [AssignName(name='err')]})
# +1: inferred.locals: ['Bar', 'Foo', '__annotations__', '__members__', '__module__', '__qualname__', '_value2member_map_', 'err', 'name']
class Error(enum.Enum):
    Foo = "foo"
    Bar = "bar"
    with "error" as err:
        pass
