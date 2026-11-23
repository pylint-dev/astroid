# Test that random.sample does not crash when cloning FunctionDef nodes.
#
# Regression test for https://github.com/pylint-dev/astroid/issues/2923
import random
random.sample([len] * 2, 1)  # inferred: List(elts=[FunctionDef(name='len')])
