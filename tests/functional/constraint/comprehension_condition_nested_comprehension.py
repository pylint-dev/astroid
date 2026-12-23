# Test that comprehension conditions constrain a name used inside an inner
# comprehension.
# +1: elt.generators[0].iter.inferred: List(elts=[Const(value=1)])
[[y for y in x] for x in [None, [1]] if x is not None]  # elt.elt.inferred: Const(value=1)
