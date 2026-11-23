# When init=False it shouldn't end up in the __init__.
from dataclasses import dataclass, field


@dataclass
class First:
    a: int

@dataclass
class Second(First):
    a: int = field(init=False, default=1)

@dataclass
class SecondChild(Second):
    a: float

@dataclass
class ThirdChild(SecondChild):
    a: str

@dataclass
class Third(First):
    a: str

# +1: inferred.args: 'self, a: int'
First.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='First'))
# +1: inferred.args: 'self'
Second.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='Second'))
# +1: inferred: UnboundMethod(name='__init__', parent=ClassDef(name='SecondChild'))
SecondChild.__init__  # inferred.args: 'self, a: float = 1'
# +1: inferred.args: 'self, a: str = 1'
ThirdChild.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='ThirdChild'))
# +1: inferred.args: 'self, a: str'
Third.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='Third'))
