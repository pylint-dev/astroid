getattr(1, 'ala', None)  # inferred: Const(value=None)
getattr(int, 'bala', int)  # inferred: ClassDef(name='int')
getattr(int, 'bala', getattr(int, 'portocala', None))  # inferred: Const(value=None)
