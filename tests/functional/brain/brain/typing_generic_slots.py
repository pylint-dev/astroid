# Test slots for Generic subclass.
from typing import Generic, TypeVar
T = TypeVar('T')
class A(Generic[T]):  # inferred: ClassDef(name='A')  # inferred.slots: ['value']
    __slots__ = ['value']
    def __init__(self, value):
        self.value = value
