def test(a, **kwargs): return a
test(*missing)  # inferred: util.Uninferable
test(*object)  # inferred: util.Uninferable
test(*1)  # inferred: util.Uninferable


def test(**kwargs): return kwargs
test(**miss)  # inferred: util.Uninferable
test(**(1, 2))  # inferred: util.Uninferable
test(**1)  # inferred: util.Uninferable
test(**{misss:1})  # inferred: util.Uninferable
test(**{object:1})  # inferred: util.Uninferable
test(**{1:1})  # inferred: util.Uninferable
test(**{'a':1, 'a':1})  # inferred: util.Uninferable

def test(a): return a
test()  # inferred: util.Uninferable
test(1, 2, 3)  # inferred: util.Uninferable

from unknown import unknown
test(*unknown)  # inferred: util.Uninferable
def test(*args): return args
test(*unknown)  # inferred: util.Uninferable
