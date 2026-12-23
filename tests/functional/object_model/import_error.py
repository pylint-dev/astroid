try:
    raise ImportError("a")
except ImportError as err:
   err.name  # inferred: Const(value='')
   err.path  # inferred: Const(value='')
