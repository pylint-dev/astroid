class MyClass:
    def __eq__(self, other):
        return True

MyClass().__eq__  # inferred: BoundMethod(name='__eq__', parent=ClassDef(name='MyClass'))
