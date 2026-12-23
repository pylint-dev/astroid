# +1: match: NamedExpr(target=AssignName(name='a'), value=Const(value=1))
if __(a := 1):  # as_string(): '(a := 1)'
    pass
# +1: match: NamedExpr(target=AssignName(name='b'), value=Name(name='test'))
if __(b := test):  # as_string(): '(b := test)'
    pass
