# Originally reported in https://github.com/pylint-dev/pylint/issues/5776.
from enum import Enum as PyEnum
class MyEnum(PyEnum):
    ENUM_KEY = "enum_value"
MyEnum.ENUM_KEY  # inferred: Instance(name='ENUM_KEY', _proxied=ClassDef(name='ENUM_KEY'))
