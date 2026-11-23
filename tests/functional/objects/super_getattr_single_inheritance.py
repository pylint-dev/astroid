class First(object):
    def test(self): pass
class Second(First):
    def test2(self): pass
class Third(Second):
    test3 = 42
    def __init__(self):
        # +1: inferred: BoundMethod(name='test2', parent=ClassDef(name='Second'), bound=ClassDef(name='Second'))
        super(Third, self).test2
        # +1: inferred: BoundMethod(name='test', parent=ClassDef(name='First'), bound=ClassDef(name='First'))
        super(Third, self).test
        # test3 is local, no MRO lookup is done.
        super(Third, self).test3  # inferred: InferenceError()
        # +2: inferred.getattr(test3): AttributeInferenceError()
        # +1: inferred.igetattr(test3): AttributeInferenceError()
        super(Third, self)  # inferred: Super()

        # Unbounds.
        # +1: inferred: FunctionDef(name='test2', parent=ClassDef(name='Second'))
        super(Third, Third).test2
        # +1: inferred: FunctionDef(name='test', parent=ClassDef(name='First'))
        super(Third, Third).test
