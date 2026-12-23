class Bar(object):
    pass
issubclass(Bar, type)  # inferred: Const(value=False)
