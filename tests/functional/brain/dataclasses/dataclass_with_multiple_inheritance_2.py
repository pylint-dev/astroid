from dataclasses import dataclass

@dataclass
class BaseParent:
    required: bool

@dataclass
class FirstChild(BaseParent):
    ...

@dataclass
class SecondChild(BaseParent):
    optional: bool = False

@dataclass
class GrandChild(FirstChild, SecondChild):
    ...

# +1: inferred.args: 'self, required: bool, optional: bool = False'
GrandChild.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='GrandChild'))
