type.__new__(type, 'a', (), {object: 1})  # inferred: ClassDef(name='a')
type.__new__(type, 'a', (), {1:2, "a":5})  # inferred: ClassDef(name='a')
