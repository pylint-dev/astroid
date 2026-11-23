class A(object):
    def __init__(self): pass
class B(A):
    def __init__(self, arg, arg2): pass
# +1: local_attr('__init__')[0]: FunctionDef(name='__init__', parent=ClassDef(name='A'))
class C(A): pass
# +1: local_attr('__init__')[0]: FunctionDef(name='__init__', parent=ClassDef(name='B'))
class D(C, B): pass  # local_attr_ancestors('__init__'): [ClassDef(name='B'), ClassDef(name='A'), ClassDef(name='object')]
