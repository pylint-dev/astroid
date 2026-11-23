# Test that __init__ is still callable.
class SuperUsingClass:
    @staticmethod
    def test():
        super(object, 1).__new__  # inferred: BoundMethod(name='__new__', parent=ClassDef(name='object'))
        super(object, 1).__init__  # inferred: BoundMethod(name='__init__', parent=ClassDef(name='object'))
class A:
    pass
A().__new__  # inferred: BoundMethod(name='__new__', parent=ClassDef(name='object'))
A().__init__  # inferred: BoundMethod(name='__init__', parent=ClassDef(name='object'))
