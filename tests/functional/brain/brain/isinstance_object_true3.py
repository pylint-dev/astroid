class Bar(object):
    pass
isinstance(Bar(), Bar)  # inferred: Const(value=True)
