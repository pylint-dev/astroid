from enum import Enum
f = Enum('Audience', ['a', 'b', 'c'])
f  # inferred: Instance(name='Audience')
# +2: inferred.igetattr(name): Const(value='')
# +1: inferred.igetattr(value): Const(value=0)
f(1)  # inferred: Instance(name='EnumAttribute', parent=FunctionDef(name='__call__'))
