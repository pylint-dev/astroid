# ``__new__`` is a static method: the class is passed explicitly.
#
# Regression test for https://github.com/pylint-dev/pylint/issues/8325
class A:
    def clone(self):
        return self.__new__(type(self))

a = A()
# +2: inferred: BoundMethod(name='__new__', parent=ClassDef(name='object'), args=Arguments(kwarg='kwargs', vararg='args'))
# +1: inferred.implicit_parameters(): 0
a.__new__  # inferred.argnames(): ['cls', 'args', 'kwargs']
a.clone()  # inferred: Instance(name='A')
