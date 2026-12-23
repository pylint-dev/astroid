class A(object):
    def test(self): pass
class B(A):
    def test_b(self): pass
class C(A): pass
class E(C, B):
    def test_e(self): pass

getattr(A(), 'test')  # inferred: BoundMethod(name='test', parent=ClassDef(name='A'), bound=Instance(name='A'))
getattr(A, 'test')  # inferred: UnboundMethod(name='test', parent=ClassDef(name='A'))
# +1: inferred: BoundMethod(name='test_b', parent=ClassDef(name='B'), _proxied=UnboundMethod(_proxied=FunctionDef(parent=ClassDef(name='B'))), bound=Instance(name='E'))
getattr(E(), 'test_b')
getattr(E(), 'test')  # inferred: BoundMethod(name='test', parent=ClassDef(name='A'), bound=Instance(name='E'))

class X(object):
    def test(self):
        getattr(self, 'test')  # inferred: BoundMethod(name='test', parent=ClassDef(name='X'), bound=Instance(name='X'))
