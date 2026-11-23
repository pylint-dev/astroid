# A parent field() without a default gives no default to the child.
from dataclasses import dataclass, field

@dataclass
class Parent:
    a: int = field(init=False)

@dataclass
class Child(Parent):
    a: int

# +1: inferred.args: 'self, a: int'
Child.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='Child'))
