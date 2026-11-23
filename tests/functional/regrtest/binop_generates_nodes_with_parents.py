def no_op(*args):
    pass
def foo(*args):
    def inner(*more_args):
        args + more_args  # inferred: Tuple(elts=[], parent=BinOp(op='+', left=Name(name='args'), right=Name(name='more_args')))
    return inner
