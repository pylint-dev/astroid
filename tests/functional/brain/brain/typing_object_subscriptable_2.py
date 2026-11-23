# Multiple inheritance with subscriptable typing alias
import typing
# +1: inferred.mro: ['typing_object_subscriptable_2.Derived', 'typing.Hashable', '_collections_abc.Hashable', 'typing.Iterator', '_collections_abc.Iterator', '_collections_abc.Iterable', 'builtins.object']
class Derived(typing.Hashable, typing.Iterator[int]):  # inferred: ClassDef(name='Derived')
    pass
