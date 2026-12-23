from typing import Type
# +2: <3.12: inferred.getattr(__class_getitem__): [FunctionDef(name='__class_getitem__')]
# +1: >=3.12: inferred.getattr(__class_getitem__): [FunctionDef(name='__class_getitem__', parent=ClassDef(name='Type'))]
Type[int]  # inferred: ClassDef(name='Type')
