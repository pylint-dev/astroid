import typing
# +1: inferred.getattr(__iter__): [FunctionDef(name='__iter__', parent=ClassDef(name='set'))]
typing.Set[int]  # inferred: ClassDef(name='Set')
