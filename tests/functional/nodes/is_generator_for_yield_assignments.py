class A:
    def test(self):
        a = yield
        while True:
            print(a)
            yield a
a = A()
# +1: inferred.is_generator(): True
a.test  # inferred: BoundMethod(name='test', parent=ClassDef(name='A'))
