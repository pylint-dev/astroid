from enum import Enum
Animal = Enum('Animal', 'ant bee cat dog')
Animal['ant']  # inferred: Instance(name='Value', parent=FunctionDef(name='__getitem__'))
Animal['ant'].name  # inferred: Const(value='')
