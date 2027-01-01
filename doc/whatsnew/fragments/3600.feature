The fields of classes that use ``typing.dataclass_transform`` (PEP 681) are now
inferred like the fields of a dataclass. The marker can be on a decorator, a base
class or a metaclass.

Refs #3600
Closes pylint-dev/pylint#7437
