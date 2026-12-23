from typing import Generic, TypeVar
T = TypeVar("T")
class Container(Generic[T]): ...
type Alias = str
Container[Alias]()  # inferred: Instance(name='Container')
