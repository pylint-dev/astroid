class C:
    def test(self): pass
    @staticmethod
    def static(): pass
    @classmethod
    def class_method(cls): pass
    def __call__(self): pass
class D(C):
    pass
class NotReallyCallableDueToPythonMisfeature(object):
    __call__ = 42
callable(C.test)  # inferred: Const(value=True)
callable(C.static)  # inferred: Const(value=True)
callable(C.class_method)  # inferred: Const(value=True)
callable(C().test)  # inferred: Const(value=True)
callable(C().static)  # inferred: Const(value=True)
callable(C().class_method)  # inferred: Const(value=True)
C  # inferred: ClassDef(name='C')
C()  # inferred: Instance(name='C')
# +1: inferred: Instance(name='NotReallyCallableDueToPythonMisfeature')
NotReallyCallableDueToPythonMisfeature()
staticmethod  # inferred: ClassDef(name='staticmethod')
classmethod  # inferred: ClassDef(name='classmethod')
property  # inferred: ClassDef(name='property')
D  # inferred: ClassDef(name='D')
D()  # inferred: Instance(name='D')
