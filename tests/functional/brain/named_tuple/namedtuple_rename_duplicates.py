from collections import namedtuple
Tuple = namedtuple("Tuple", "abc abc abc", rename=True)
# +1: inferred.locals: ['_1', '_2', '__annotations__', '__module__', '__qualname__', '_asdict', '_fields', '_make', '_replace', 'abc']
Tuple  # inferred: ClassDef(name='Tuple')
