# Check that we don't have recursive attribute access for metaclass.
class A(object): pass  # getattr(mro): [BoundMethod(name='mro', parent=ClassDef(name='type'))]
