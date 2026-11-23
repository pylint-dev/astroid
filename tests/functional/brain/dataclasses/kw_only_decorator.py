# Test that we update the signature correctly based on the keyword.
from dataclasses import dataclass

@dataclass(kw_only=True)
class Foo:
    a: int
    e: str


@dataclass(kw_only=False)
class Bar(Foo):
    c: int


@dataclass(kw_only=False)
class Cee(Bar):
    d: int


@dataclass(kw_only=True)
class Dee(Cee):
    ee: int


# +1: inferred.args: 'self, *, a: int, e: str'
Foo.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='Foo'))
# +1: inferred.args: 'self, c: int, *, a: int, e: str'
Bar.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='Bar'))
# +1: inferred.args: 'self, c: int, d: int, *, a: int, e: str'
Cee.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='Cee'))
# +1: inferred.args: 'self, c: int, d: int, *, a: int, e: str, ee: int'
Dee.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='Dee'))
