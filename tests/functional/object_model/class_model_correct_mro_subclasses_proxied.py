class A(object):
    pass
# +1: inferred: BoundMethod(name='mro', parent=ClassDef(name='type'), _proxied=FunctionDef(name='mro', parent=ClassDef(name='type')), bound=ClassDef(name='type'))
A.mro
# +1: inferred: BoundMethod(name='__subclasses__', parent=ClassDef(name='type'), _proxied=FunctionDef(name='__subclasses__', parent=ClassDef(name='type')), bound=ClassDef(name='type'))
A.__subclasses__
