from random import sample
class A: pass
sample(list({1: A()}.values()), 1)  # inferred: List(elts=[Call(func=Name(name='A'))])
