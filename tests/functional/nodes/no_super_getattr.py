class A(object):
    def test(self):
        pass
# +2: inferred.getattr(__missssing__): AttributeInferenceError()
# +1: inferred.getattr(__name__): [Const(value='test')]
meth = A.test  # inferred: UnboundMethod(name='test', parent=ClassDef(name='A'))
