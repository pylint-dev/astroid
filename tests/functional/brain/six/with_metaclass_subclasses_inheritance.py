class A(type):
    def test(cls):
        return cls

class C:
    pass

import six
class B(six.with_metaclass(A, C)):
    pass

B  # inferred: ClassDef(name='B', bases=[Call(func=Attribute(attrname='with_metaclass', expr=Name(name='six')), args=[Name(name='A'), Name(name='C')]), *_])  # inferred.ancestors(): ['with_metaclass_subclasses_inheritance.C', 'builtins.object']  # inferred.ancestors().name: ['C', 'object']
