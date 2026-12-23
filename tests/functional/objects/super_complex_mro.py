class A(object):
    def spam(self): return "A"
    def foo(self): return "A"
    @staticmethod
    def static(self): pass
class B(A):
    def boo(self): return "B"
    def spam(self): return "B"
class C(A):
    def boo(self): return "C"
class E(C, B):
    def __init__(self):
        # +1: inferred: [BoundMethod(name='boo', bound=ClassDef(name='B')), BoundMethod(name='boo', bound=ClassDef(name='C'))]
        super(E, self).boo
        # +1: inferred: BoundMethod(name='boo', parent=ClassDef(name='B'), bound=ClassDef(name='B'))
        super(C, self).boo
        # +1: inferred: [BoundMethod(name='spam', bound=ClassDef(name='A')), BoundMethod(name='spam', bound=ClassDef(name='B'))]
        super(E, self).spam
        # +1: inferred: BoundMethod(name='foo', parent=ClassDef(name='A'), bound=ClassDef(name='A'))
        super(E, self).foo
        super(E, self).static  # inferred: FunctionDef(name='static', parent=ClassDef(name='A'))
