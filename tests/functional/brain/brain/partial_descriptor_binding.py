from functools import partial

def test(x):
    return x

p = partial(test, x=1)
a = p.__get__({})
# +1: inferred: BoundMethod(name='test', _proxied=UnboundMethod(_proxied=PartialFunction(name='test')))
a
a()  # inferred: Const(value=1)  # inferred._proxied._proxied: AttributeError()
