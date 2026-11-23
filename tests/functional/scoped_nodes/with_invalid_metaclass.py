class InvalidAsMetaclass: ...

# +1: inferred.metaclass: 'with_invalid_metaclass.InvalidAsMetaclass'
class Invalid(metaclass=InvalidAsMetaclass()):  # inferred: ClassDef(name='Invalid')
    pass
