class Outer:
    class Inner:
        data = 123

class Test(Outer.Inner):
    pass
# +1: inferred.igetattr(data): Const(value=123)
Test  # inferred: ClassDef(name='Test')
Test.data  # inferred: Const(value=123)
