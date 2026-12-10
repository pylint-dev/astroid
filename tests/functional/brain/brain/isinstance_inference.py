# type type
isinstance(type, type)  # inferred: Const(True)
# object type
isinstance(object, type)  # inferred: Const(True)
# type object
isinstance(type, object)  # inferred: Const(True)
# Make sure isinstance can check builtin int types
isinstance(1, int)  # inferred: Const(True)
# isinstance int false
isinstance('a', int)  # inferred: Const(False)
# Make sure isinstance can check builtin str types
isinstance('a', str)  # inferred: Const(True)
# isinstance str false
isinstance(1, str)  # inferred: Const(False)
# obj just has to be an instance of ANY class/type on the right
isinstance(1, (str, int))  # inferred: Const(True)
# PEP 604 unions behave like the tuple of their members
isinstance(1, int | str)  # inferred: Const(True)
# isinstance pep604 union false
isinstance(1.5, int | str)  # inferred: Const(False)
# Chained unions are flattened during inference
isinstance('a', int | str | bytes)  # inferred: Const(True)
# The None member of a union is matched against NoneType
isinstance(None, int | None)  # inferred: Const(True)
# isinstance pep604 union with none false
isinstance('a', int | None)  # inferred: Const(False)
# Unions nested in a tuple classinfo behave like tuples of types
isinstance(1, (int | str, bytes))  # inferred: Const(True)
# isinstance tuple with pep604 union false
isinstance(1, (float | complex, bytes))  # inferred: Const(False)
# isinstance type false2
isinstance(1, type)  # inferred: Const(False)
# isinstance allows bad type short-circuting
isinstance(1, (int, 1))  # inferred: Const(True)
# The second argument must be a class or a tuple of classes
isinstance(int, 1)  # inferred: InferenceError
# isinstance does not allow keywords
isinstance(1, class_or_tuple=int)  # inferred: InferenceError
# isinstance must have two arguments
isinstance(1, int, str)  # inferred: InferenceError
# first param is uninferable
isinstance(something, int)  # inferred: InferenceError
