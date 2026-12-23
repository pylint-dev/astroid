str(s)  # inferred: Const(value='')
str('a')  # inferred: Const(value='a')
str(some_object())  # inferred: Const(value='')
str(7**10000)  # inferred: Const(value='')
