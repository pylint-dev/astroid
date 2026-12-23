# +1: inferred.slots: ['a', 'b', 'c']
class NodeBase(object):  # inferred: ClassDef(name='NodeBase')
    __slots__ = "a", "b"

    if Options.isFullCompat():
        __slots__ += ("c",)
