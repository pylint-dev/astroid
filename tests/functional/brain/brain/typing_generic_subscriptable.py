# Test typing.Generic is subscriptable with __class_getitem__ (added in PY37)
from typing import Generic, TypeVar
T = TypeVar('T')
# +1: inferred.getattr(__class_getitem__): [FunctionDef(name='__class_getitem__')]
Generic[T]  # inferred: ClassDef(name='Generic')
