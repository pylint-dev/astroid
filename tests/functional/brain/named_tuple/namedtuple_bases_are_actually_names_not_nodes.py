from collections import namedtuple
Tuple = namedtuple("Tuple", field_names="a b c", rename=UNINFERABLE)
Tuple  # inferred: ClassDef(name='Tuple', bases=[Name(name='tuple'), *_])
