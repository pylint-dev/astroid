class Pouet:
    __name__ = "pouet"
# +1: inferred.getattr(__name__): [AssignName(name='__name__')]
p1 = Pouet()  # inferred: Instance(name='Pouet')

class PouetPouet(Pouet): pass
# +1: inferred.getattr(__name__): [AssignName(name='__name__')]
p2 = Pouet()  # inferred: Instance(name='Pouet')

class NoName: pass  # getattr(__name__): [Const(value='NoName')]
# +1: inferred.getattr(__name__): AttributeInferenceError()
p3 = NoName()  # inferred: Instance(name='NoName')
