from typing import NamedTuple

# +1: getattr(as_string): [FunctionDef(name='as_string', parent=ClassDef(name='X'))]
class X(NamedTuple):
    a: int
    b: int
    def as_string(self):
        return '%s' % self.a
    def as_integer(self):
        return 2 + 3
X().as_integer()  # inferred: Const(value=5)
