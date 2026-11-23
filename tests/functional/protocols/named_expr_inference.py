if (a := 2) == 2:
    a  # inferred: Const(value=2)


# Test a function call
def test():
    return 24

if (a := test()):
    a  # inferred: Const(value=24)

# Normal assignments in sequences
{ (a:= 4) }  # inferred: Set(elts=[Const(value=4)])
[ (a:= 5) ]  # inferred: List(elts=[Const(value=5)])

# Something more complicated
def test(value=(p := 24)): return p
[ y:= test()]  # inferred: List(elts=[Const(value=24)])

# Priority assignment
(x := 1, 2)
x  # inferred: Const(value=1)
