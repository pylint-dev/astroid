try:
    raise ImportError("a")
except ImportError as err:
   # +1: inferred.igetattr(__class__): ClassDef(name='ImportError')
   err  # inferred: ExceptionInstance(name='ImportError')
