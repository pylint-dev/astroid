# Test that equality constraint is satisfied when either operand is uninferable.
def f1(x):
    if x == 3:
        x  # inferred: util.Uninferable

    if x != 3:
        x  # inferred: util.Uninferable

def f2(y):
    x = 3
    if x == y:
        x  # inferred: Const(value=3)

    if x != y:
        x  # inferred: Const(value=3)
