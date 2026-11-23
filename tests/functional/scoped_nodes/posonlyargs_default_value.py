# +1: args.default_value('c'): Const(value=2)
def func(a, b=1, /, c=2): pass  # args.default_value('b'): Const(value=1)
