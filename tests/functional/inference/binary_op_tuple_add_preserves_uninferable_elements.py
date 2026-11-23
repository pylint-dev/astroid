from missing import Unknown

# +1: inferred: Tuple(elts=[Unknown(), Const(value=1), Const(value=2), Unknown()])
(Unknown, 1) + (2, Unknown)
