class Parent:
    def __init__(self):
        self.data = 123

class Test(Parent):
    pass
t = Test()
# +1: inferred.igetattr(data): Const(value=123)
t  # inferred: Instance(name='Test')
