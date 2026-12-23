# Test that a condition matching no supported constraint doesn't filter.
[L for L in [[1, 2], [3, 4]] if sum(L) == 3]  # elt.inferred: [List(elts=[Const(value=1), Const(value=2)]), List(elts=[Const(value=3), Const(value=4)])]
