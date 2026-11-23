# Test that an attribute in a child does not get put at the end of the init.
from dataclass import dataclass


@dataclass
class Parent:
    a: str
    b: str


@dataclass
class Child(Parent):
    c: str
    a: str


@dataclass(kw_only=True)
class KeywordOnlyParent:
    a: int
    b: str


@dataclass
class NormalChild(KeywordOnlyParent):
    c: str
    a: str


@dataclass(kw_only=True)
class KeywordOnlyChild(KeywordOnlyParent):
    c: str
    a: str


# +1: inferred.args: 'self, a: str, b: str, c: str'
Child.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='Child'))
# +1: inferred: UnboundMethod(name='__init__', parent=ClassDef(name='NormalChild'))
NormalChild.__init__  # inferred.args: 'self, a, c: str, *, b: str'
# +1: inferred: UnboundMethod(name='__init__', parent=ClassDef(name='KeywordOnlyChild'))
KeywordOnlyChild.__init__  # inferred.args: 'self, *, a: str, b: str, c: str'
