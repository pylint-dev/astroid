# Check that type object has the __class_getitem__ method
# when it is used as a subscript
# +1: annotation.value.inferred.getattr(__class_getitem__)[0]: FunctionDef(name='__class_getitem__', parent=ClassDef(name='type'))
a: type[int] = int  # annotation.value.inferred: ClassDef(name='type')
