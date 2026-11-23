# Test that _alias() calls can be inferred.
from typing import _alias
# +1: value: Call(func=Name(name='_alias'), args=[Name(name='int'), Name(name='float')])
x = _alias(int, float)  # value.inferred: ClassDef(name='x', bases=[ClassDef(name='int')])
