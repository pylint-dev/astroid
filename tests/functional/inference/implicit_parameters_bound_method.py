class A(type):
    @classmethod
    def test(cls, first): return first
    def __new__(cls, name, bases, dictionary):
        return super().__new__(cls, name, bases, dictionary)

# +1: inferred.implicit_parameters(): 1
A.test  # inferred: BoundMethod(name='test', parent=ClassDef(name='A'))
# +1: inferred.implicit_parameters(): 0
A.__new__  # inferred: BoundMethod(name='__new__', parent=ClassDef(name='A'))
