# Test that the first argument to an exception does not need to be a str.
# +1: inferred.getattr(args): [Instance(name='tuple')]
BaseException()  # inferred: ExceptionInstance(name='BaseException')
