import typing
# +1: inferred.getattr(__iter__): [FunctionDef(name='__iter__', parent=ClassDef(name='frozenset'))]
typing.FrozenSet[int]  # inferred: ClassDef(name='FrozenSet')
