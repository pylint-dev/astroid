# type type
issubclass(type, type)  # inferred: Const(value=True)
# object type
issubclass(object, type)  # inferred: Const(value=False)
# type object
issubclass(type, object)  # inferred: Const(value=True)
# issubclass same class
issubclass(int, int)  # inferred: Const(value=True)
# issubclass not the same class
issubclass(str, int)  # inferred: Const(value=False)
# obj just has to be a subclass of ANY class/type on the right
issubclass(int, (str, int))  # inferred: Const(value=True)
# PEP 604 unions behave like the tuple of their members
issubclass(bool, int | str)  # inferred: Const(value=True)
# issubclass pep604 union false
issubclass(float, int | str)  # inferred: Const(value=False)
# The None member of a union is matched against NoneType
issubclass(type(None), int | None)  # inferred: Const(value=True)
# issubclasss allows bad type short-circuting
issubclass(int, (int, 1))  # inferred: Const(value=True)
# The second argument must be a class or a tuple of classes
issubclass(int, 1)  # inferred: InferenceError()
# issubclass does not allow keywords
issubclass(int, class_or_tuple=int)  # inferred: InferenceError()
# issubclass must have two arguments
issubclass(int, int, str)  # inferred: InferenceError()
