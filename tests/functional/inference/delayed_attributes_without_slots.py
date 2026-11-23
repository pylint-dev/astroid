class A(object):
    __slots__ = ('a', )
a = A()
a.teta = 24
a.a = 24
# +2: inferred.getattr(a): [AssignAttr(attrname='a', expr=Name(name='a'))]
# +1: inferred.getattr(teta): AttributeInferenceError()
a  # inferred: Instance(name='A')
