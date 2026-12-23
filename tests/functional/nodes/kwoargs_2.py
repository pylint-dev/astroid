# +2: args.is_argument('x'): True
# +1: match: FunctionDef(args=Arguments(kw_defaults=[Const(value='default')]))
def func(*, x = "default"):  # args: "*, x='default'"
    pass
