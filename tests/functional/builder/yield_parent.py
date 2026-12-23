# Check if we added discard nodes as yield parent (w/ compiler).
# +1: match: FunctionDef(body=[Expr(value=Yield(value=Const(value=0))), If(body=[Expr(value=Yield(value=Name(name='more'))), *_]), *_])
def yiell():
    yield 0
    if no:
        yield more
