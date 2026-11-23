class A(object): pass  # getattr(__bases__): [AssignAttr(attrname='__bases__', expr=Name(name='A')), Tuple(elts=[ClassDef(name='object')])]
class B(object): pass

A.__bases__ += (B,)
