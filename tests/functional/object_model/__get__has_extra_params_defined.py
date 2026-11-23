def test(self): return 42
# +1: inferred.args: 'self, type'
test.__get__  # inferred: BoundMethod(name='test')
