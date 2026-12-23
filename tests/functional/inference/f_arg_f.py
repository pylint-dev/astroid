def f(f=1):
    return f

a = f()  # inferred: Const(value=1)
