class Bar(object):
    pass
issubclass(Bar, Bar)  # inferred: Const(value=True)
