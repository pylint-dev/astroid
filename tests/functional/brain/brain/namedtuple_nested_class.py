from typing import NamedTuple

class Example(NamedTuple):
    class Foo:
        bar = "bar"

# +2: inferred.getattr(Foo)[0]: ClassDef(name='Foo', parent=ClassDef(name='Example'))
# +1: inferred.getattr(Foo)[0].getattr(bar)[0].inferred: Const(value='bar')
Example  # inferred: ClassDef(name='Example')
