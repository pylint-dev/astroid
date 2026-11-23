class A:
    def foo(self): ...

    def foo(self):
        yield

A().foo()  # inferred: Generator(name='generator', parent=FunctionDef(name='foo'))
