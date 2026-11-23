from collections import namedtuple
# +1: inferred.instance_attrs: ['a', 'b']
A = namedtuple('A', ['a', 'b'])  # inferred: ClassDef(name='A')
# +1: inferred.instance_attrs: ['a', 'b']
B = namedtuple('B', 'a b')  # inferred: ClassDef(name='B')
