# Make sure partials are not automatically assigned.
from functools import partial
def test(a, b):
    return a + b
def scope():
    test2 = partial(test, 1)
    # +2: inferred.parent.scope(): FunctionDef(name='scope')
    # +1: inferred.root(): Module(name='partial_does_not_affect_scope')
    test2  # inferred: PartialFunction(name='test')
