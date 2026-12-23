class A(object): pass
def test(self): return 42
f = test.__get__(A(), A)
f  # inferred: BoundMethod(name='test', _proxied=UnboundMethod(_proxied=FunctionDef(name='test')))
f()  # inferred: Const(value=42)
