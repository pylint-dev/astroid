import collections
a = collections.namedtuple( 'a', ['b c'] )
# +1: inferred.locals: ['__annotations__', '__module__', '__qualname__', '_asdict', '_fields', '_make', '_replace']
a  # inferred: ClassDef(name='a')
