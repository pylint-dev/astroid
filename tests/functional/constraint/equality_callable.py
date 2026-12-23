# Test constraint for equality of callables.
class Foo:
    pass

def bar():
    pass

baz = lambda i : i

x, y, z = Foo, bar, baz

if x == Foo:
    x  # inferred: ClassDef(name='Foo')
if x != Foo:
    x  # inferred: util.Uninferable

if y == bar:
    y  # inferred: FunctionDef(name='bar')
if y != bar:
    y  # inferred: util.Uninferable

if z == baz:
    z  # inferred: Lambda(name='<lambda>')
if z != baz:
    z  # inferred: util.Uninferable
