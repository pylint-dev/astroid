def test():
   "a"
   yield

gen = test()
gen.__name__  # inferred: Const(value='test')
gen.__doc__  # inferred: Const(value='a')
gen.gi_code  # inferred: util.Uninferable
gen.gi_frame  # inferred: util.Uninferable
gen.send  # inferred: BoundMethod(name='send', parent=ClassDef(name='generator'))
gen.__enter__  # inferred: BoundMethod(name='__enter__', parent=ClassDef(name='object'))
gen.__exit__  # inferred: BoundMethod(name='__exit__', parent=ClassDef(name='object'))
