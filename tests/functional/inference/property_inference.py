class A:
    @property
    def test(self):
        return 42

    @test.setter
    def test(self, value):
        return "banco"

# +1: inferred: [Property(name='test', type='property', parent=ClassDef(name='A')), UnboundMethod(name='test', type='method', parent=ClassDef(name='A'))]
A.test
A().test  # inferred: [BoundMethod(name='test', parent=ClassDef(name='A')), Const(value=42)]
A.test.fget(A)  # inferred: Const(value=42)
A.test.fset(A, "a_value")  # inferred: Const(value='banco')
A.test.setter  # inferred: FunctionDef(name='setter', parent=Property(name='test'))
A.test.getter  # inferred: FunctionDef(name='getter', parent=Property(name='test'))
A.test.deleter  # inferred: FunctionDef(name='deleter', parent=Property(name='test'))
