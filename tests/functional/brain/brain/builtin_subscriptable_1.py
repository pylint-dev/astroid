# Starting with python3.9 builtin types such as list are subscriptable.
# Any builtin class such as "enumerate" or "staticmethod" also works.
# +1: inferred.getattr(__iter__): [FunctionDef(name='__iter__', parent=ClassDef(name='tuple'))]
tuple[int]  # inferred: ClassDef(name='tuple')
