def func(a,  # match: FunctionDef(args=Arguments(fromlineno=1, is_statement=False))
    b): pass
# +1: inferred: Lambda(name='<lambda>', args=Arguments(fromlineno=4, is_statement=False, tolineno=4))
x = lambda x: None
