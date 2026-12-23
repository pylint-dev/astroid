# +1: instantiate_class().getattr(mro): AttributeInferenceError()
class A(object):  # getattr(mro): [BoundMethod(name='mro', parent=ClassDef(name='type'))]
    pass
