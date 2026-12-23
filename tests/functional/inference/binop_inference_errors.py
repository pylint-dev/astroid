from unknown import Unknown
class A(object):
   def __add__(self, other): return NotImplemented
class B(object):
   def __add__(self, other): return Unknown
A() + Unknown  # inferred: util.Uninferable
Unknown + A()  # inferred: util.Uninferable
B() + A()  # inferred: util.Uninferable
A() + B()  # inferred: util.Uninferable
