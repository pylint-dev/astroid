class Index(object):
    def __index__(self): return 2
class NotIndex(object): pass
class NotIndex2(object):
    def __index__(self): return None
a = [1, 2]
# +1: inferred.itered(): [Const(value=1), Const(value=2), Const(value=1), Const(value=2)]
a * Index()  # inferred: List(elts=[Const(value=1), Const(value=2), Const(value=1), Const(value=2)])
a * NotIndex()  # inferred: util.Uninferable
a * NotIndex2()  # inferred: util.Uninferable
