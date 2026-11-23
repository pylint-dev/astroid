from enum import Enum
Animal = Enum('Animal', 'ant bee cat dog')
# +1: inferred.getattr(__iter__): [FunctionDef(name='__iter__', parent=ClassDef(name='EnumMeta'))]
Animal  # inferred: Instance(name='Animal')
