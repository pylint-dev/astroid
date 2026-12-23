def choose():
    value = 1
    if value < 0:
        value = -value
    return value

(0, choose()) + (2,)  # inferred: Tuple(elts=[Const(value=0), Unknown(), Const(value=2)])
