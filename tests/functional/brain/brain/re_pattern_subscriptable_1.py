# Test re.Pattern and re.Match are subscriptable in PY39+
import re
# +1: inferred.getattr(__class_getitem__): [FunctionDef(name='__class_getitem__')]
re.Pattern[str]  # inferred: ClassDef(name='Pattern')
