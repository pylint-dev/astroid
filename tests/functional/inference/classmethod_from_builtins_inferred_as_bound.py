import builtins

class Foo():
    @classmethod
    def bar1(cls, text):
        pass

    @builtins.classmethod
    def bar2(cls, text):
        pass

Foo.bar1  # inferred: BoundMethod(name='bar1', parent=ClassDef(name='Foo'))
Foo.bar2  # inferred: BoundMethod(name='bar2', parent=ClassDef(name='Foo'))
