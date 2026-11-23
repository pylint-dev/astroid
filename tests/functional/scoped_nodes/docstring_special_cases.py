def f1(var: tuple = ()):  # doc_node: Const(value='Hello World', lineno=2, col_offset=4, end_lineno=2, end_col_offset=17)
    'Hello World'

# +1: doc_node: Const(value='Hello World', lineno=6, col_offset=4, end_lineno=6, end_col_offset=17)
def f2() -> "just some comment with an open bracket(":
    'Hello World'

# +1: doc_node: Const(value='Hello World', lineno=10, col_offset=4, end_lineno=10, end_col_offset=17)
def f3() -> "Another comment with a colon: ":
    'Hello World'

def f4():  # doc_node: Const(value='Hello World', lineno=14, col_offset=4, end_lineno=14, end_col_offset=17)
    # It should work with comments too
    'Hello World'
