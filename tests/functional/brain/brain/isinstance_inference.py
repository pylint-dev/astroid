# type type
isinstance(type, type)  # inferred: Const(value=True)
# object type
isinstance(object, type)  # inferred: Const(value=True)
# type object
isinstance(type, object)  # inferred: Const(value=True)
# Make sure isinstance can check builtin int types
isinstance(1, int)  # inferred: Const(value=True)
# isinstance int false
isinstance('a', int)  # inferred: Const(value=False)
# Make sure isinstance can check builtin str types
isinstance('a', str)  # inferred: Const(value=True)
# isinstance str false
isinstance(1, str)  # inferred: Const(value=False)
# obj just has to be an instance of ANY class/type on the right
isinstance(1, (str, int))  # inferred: Const(value=True)
# PEP 604 unions behave like the tuple of their members
isinstance(1, int | str)  # inferred: Const(value=True)
# isinstance pep604 union false
isinstance(1.5, int | str)  # inferred: Const(value=False)
# Chained unions are flattened during inference
isinstance('a', int | str | bytes)  # inferred: Const(value=True)
# The None member of a union is matched against NoneType
isinstance(None, int | None)  # inferred: Const(value=True)
# isinstance pep604 union with none false
isinstance('a', int | None)  # inferred: Const(value=False)
# Unions nested in a tuple classinfo behave like tuples of types
isinstance(1, (int | str, bytes))  # inferred: Const(value=True)
# isinstance tuple with pep604 union false
isinstance(1, (float | complex, bytes))  # inferred: Const(value=False)
# isinstance type false2
isinstance(1, type)  # inferred: Const(value=False)
# isinstance allows bad type short-circuting
isinstance(1, (int, 1))  # inferred: Const(value=True)
# The second argument must be a class or a tuple of classes
isinstance(int, 1)  # inferred: InferenceError()
# isinstance does not allow keywords
isinstance(1, class_or_tuple=int)  # inferred: InferenceError()
# isinstance must have two arguments
isinstance(1, int, str)  # inferred: InferenceError()
# first param is uninferable
isinstance(something, int)  # inferred: InferenceError()
