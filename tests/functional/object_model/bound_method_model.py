class A:
    def test(self): pass
a = A()
a.test.__func__  # inferred: FunctionDef(name='test', parent=ClassDef(name='A'))
a.test.__self__  # inferred: Instance(name='A')
