# Test that unhashable builtin types have __hash__ = None.
# +1: inferred.getattr(__hash__): [BoundMethod(name='__hash__', parent=ClassDef(name='object')), BoundMethod(name='__hash__', parent=ClassDef(name='type')), Const(value=None), FunctionDef(name='__hash__', parent=ClassDef(name='object'))]
list  # inferred: ClassDef(name='list')
