try:
    1/0
except OSError as exc:
    exc  # inferred: ExceptionInstance(name='OSError')  # inferred.igetattr(strerror): Const(value='')
