# Test that all conditions apply to the element expression and that earlier
# conditions also guard later ones.
# +1: generators[0].ifs[1].left.inferred: [Const(value=3), Const(value=4)]
[x for x in [None, 3, 4] if x is not None if x == 3]  # elt.inferred: Const(value=3)
