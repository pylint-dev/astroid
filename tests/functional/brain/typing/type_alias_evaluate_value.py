type Alias = str
# +3: >=3.14: inferred: Instance(name='TypeAliasType')
# +2: <3.14: inferred.getattr(evaluate_value): AttributeInferenceError()
# +1: >=3.14: inferred.getattr(evaluate_value): [FunctionDef(name='evaluate_value', parent=ClassDef(name='TypeAliasType'))]
Alias  # <3.14: inferred: Instance(name='TypeAliasType')
