# +2: inferred.getattr(missing): AttributeInferenceError()
# +1: inferred: ClassDef(name='A', basenames=['object'], locals={'a': [Const(value=1)], 'b': [Const(value=2)]})
type('A', (object, ), {"a": 1, "b": 2, missing: 3})
