from typing import NamedTuple

class Example(NamedTuple):
    CLASS_ATTR = "class_attr"
    mything: int

# +2: inferred.getattr(CLASS_ATTR)[0]: AssignName(name='CLASS_ATTR')
# +1: inferred.getattr(CLASS_ATTR)[0].inferred: Const(value='class_attr')
Example(mything=1)  # inferred: Instance(name='Example')
