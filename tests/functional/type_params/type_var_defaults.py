# +1: match: TypeAlias(type_params=[TypeVar(name=AssignName(name='T'), bound=Name(name='int'), default_value=Name(name='int')), *_])
type Point[T: int = int] = T
