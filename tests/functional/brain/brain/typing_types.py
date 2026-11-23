from typing import TypeVar, Iterable, Tuple, NewType, Dict, Union
TypeVar('MyTypeVar', int, float, complex)  # inferred: ClassDef(name='MyTypeVar')
Iterable[Tuple[MyTypeVar, MyTypeVar]]  # inferred: ClassDef(name='Iterable')
TypeVar('AnyStr', str, bytes)  # inferred: ClassDef(name='AnyStr')
NewType('UserId', str)  # inferred: ClassDef(name='UserId')
Dict[str, str]  # inferred: ClassDef(name='Dict')
Union[int, str]  # inferred: ClassDef(name='Union')
