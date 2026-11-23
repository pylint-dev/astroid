class A: pass
hasattr(int, 'ala')  # inferred: Const(value=False)
hasattr({}, 'bala')  # inferred: Const(value=False)
hasattr(A(), 'portocala')  # inferred: Const(value=False)
