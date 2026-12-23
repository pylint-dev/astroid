from collections import namedtuple
SomeClass = namedtuple('SomeClass', ['name'])
items = [SomeClass(name='some name')]

some_str = ''
some_str += ', '.join(__(item) for item in items)  # inferred: Instance(name='SomeClass')
