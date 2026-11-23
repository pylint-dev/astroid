# Test that builtins alias, such as typing.List, are subscriptable
import typing
# +1: inferred.getattr(__iter__): [FunctionDef(name='__iter__', parent=ClassDef(name='list'))]
typing.List[int]  # inferred: ClassDef(name='List')
