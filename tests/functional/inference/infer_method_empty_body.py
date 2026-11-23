class A:
    def foo(self): ...

A().foo()  # inferred: util.Uninferable
