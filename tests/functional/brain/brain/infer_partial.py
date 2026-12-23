from functools import partial
def test(a, b):
    '''Docstring'''
    return a + b
# +3: func: Call(func=Name(name='partial'), args=[Name(name='test'), Const(value=1)])
# +2: func.inferred: PartialFunction(name='test', doc_node=Const(value='Docstring'), lineno=2, col_offset=0, end_lineno=4, end_col_offset=16)
# +1: func.inferred.as_string(): '\ndef test(a, b):\n    """Docstring"""\n    return a + b'
partial(test, 1)(3)
