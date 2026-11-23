def func(a):  # inferred: FunctionDef(name='func')
    if tuple() + (a[1],) in set():
        raise Exception()
