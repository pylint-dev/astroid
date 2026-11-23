# We use a generator to test this model.
def test():
   "a"
   yield

gen = test()
# +2: inferred: BoundMethod(name='__enter__', parent=ClassDef(name='object'), _proxied=BoundMethod(_proxied=FunctionDef(name='__enter__', parent=ClassDef(name='object'), args=Arguments(args=[AssignName(name='self'), *_]))), bound=Generator(name='generator', parent=FunctionDef(name='test')))
# +1: inferred.bound._proxied.qname(): 'builtins.generator'
gen.__enter__  # inferred._proxied._proxied.args.args: 'self'
# +1: inferred: BoundMethod(name='__exit__', parent=ClassDef(name='object'), _proxied=BoundMethod(_proxied=FunctionDef(name='__exit__', parent=ClassDef(name='object'), args=Arguments(args=[AssignName(name='self'), AssignName(name='exc_type'), AssignName(name='exc_value'), AssignName(name='traceback'), *_]))))
gen.__exit__  # inferred._proxied._proxied.args.args: 'self, exc_type, exc_value, traceback'
