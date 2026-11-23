# Test that random.sample does not crash when cloning ClassDef nodes.
#
# Regression test for https://github.com/pylint-dev/astroid/issues/2923
import random
random.sample([dict] * 2, 1)  # inferred: List(elts=[ClassDef(name='dict')])
